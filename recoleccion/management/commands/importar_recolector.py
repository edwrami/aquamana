"""Trae a SIAA los datos de la app «Recolectores Aquamaná» (su propia base de datos).

    python manage.py importar_recolector --simular          # solo cuenta y muestra qué haría
    python manage.py importar_recolector                    # importa (lee DATABASE_URL de ../Recolector/.env)
    python manage.py importar_recolector --origen postgresql://...   o   --origen C:/ruta/db.sqlite3

- Los usuarios conservan su documento y su misma contraseña (se copia el hash, nunca la clave).
- Los administradores del Recolector reciben el rol «Recolección (camiones y ciudadanos)»; no quedan como
  superusuarios de SIAA.
- Se puede ejecutar más de una vez: lo que ya existe (mismo documento o misma placa) no se duplica.
- Las suscripciones a avisos se copian: siguen sirviendo si la app conserva la misma dirección y las mismas
  claves VAPID del Recolector.
"""
import sqlite3
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from recoleccion.models import (Comentario, Novedad, PerfilRecoleccion, SuscripcionPush, UbicacionEmpleado,
                                UbicacionVehiculo, Vehiculo)

User = get_user_model()
ROL = "Recolección (camiones y ciudadanos)"
LOTE = 5000


def _url_desde_env(ruta):
    if not ruta.exists():
        return ""
    for linea in ruta.read_text(encoding="utf-8-sig").splitlines():
        if linea.strip().startswith("DATABASE_URL="):
            return linea.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


class Origen:
    def __init__(self, url):
        if url.lower().startswith(("postgres://", "postgresql://")):
            import psycopg
            self.con = psycopg.connect(url, connect_timeout=15)
            self.ph = "%s"
        else:
            if not Path(url).exists():
                raise CommandError(f"No existe la base {url}")
            self.con = sqlite3.connect(url)
            self.ph = "?"

    def tabla(self, nombre):
        cur = self.con.cursor()
        try:
            cur.execute(f"SELECT * FROM {nombre}")
        except Exception:
            self.con.rollback()
            return []
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, fila)) for fila in cur.fetchall()]

    def cerrar(self):
        self.con.close()


def _sin_auto_now(*modelos):
    """Conserva las fechas originales (auto_now_add las reemplazaría por la de hoy)."""
    campos = []
    for m in modelos:
        for f in m._meta.fields:
            if getattr(f, "auto_now_add", False) or getattr(f, "auto_now", False):
                campos.append((f, f.auto_now_add, f.auto_now))
                f.auto_now_add = f.auto_now = False
    return campos


def _restaurar(campos):
    for f, add, now in campos:
        f.auto_now_add, f.auto_now = add, now


class Command(BaseCommand):
    help = "Importa usuarios, vehículos, recorridos, novedades, comentarios y empleados del Recolector."

    def add_arguments(self, p):
        p.add_argument("--origen", help="URL postgresql:// o ruta a db.sqlite3 del Recolector")
        p.add_argument("--env", help="Archivo .env del Recolector (por defecto ../Recolector/.env)")
        p.add_argument("--simular", action="store_true", help="No guarda nada: solo informa")

    def handle(self, *args, **o):
        url = o["origen"] or _url_desde_env(Path(o["env"]) if o["env"] else
                                            Path(settings.BASE_DIR).parent / "Recolector" / ".env")
        if not url:
            raise CommandError("Indique --origen (URL de la base del Recolector) o --env con su archivo .env.")
        src = Origen(url)
        try:
            datos = {t: src.tabla(t) for t in ("usuarios_usuario", "empleados_empleado", "empleados_empleadoubicacion",
                                               "vehiculos_vehiculo", "vehiculos_historialubicacion",
                                               "vehiculos_novedad", "vehiculos_comentario",
                                               "vehiculos_pushsubscription")}
        finally:
            src.cerrar()
        for t, filas in datos.items():
            self.stdout.write(f"  {t}: {len(filas)} registros")
        if o["simular"]:
            self._choques(datos["usuarios_usuario"])
            self.stdout.write(self.style.WARNING("Simulación: no se guardó nada."))
            return
        campos = _sin_auto_now(Vehiculo, UbicacionVehiculo, UbicacionEmpleado, Novedad, Comentario, PerfilRecoleccion)
        try:
            with transaction.atomic():
                resumen = self._importar(datos)
        finally:
            _restaurar(campos)
        for k, v in resumen.items():
            self.stdout.write(f"  {k}: {v}")
        self.stdout.write(self.style.SUCCESS("Importación terminada."))

    def _choques(self, usuarios):
        for u in usuarios:
            doc = (u.get("identificacion") or "").strip()
            if doc and User.objects.filter(username=doc).exists() and not PerfilRecoleccion.objects.filter(
                    documento=doc).exists():
                self.stdout.write(self.style.WARNING(f"  El documento {doc} ya es un usuario de SIAA: no se importará."))

    def _importar(self, d):
        r = {"usuarios nuevos": 0, "usuarios ya existentes": 0, "usuarios omitidos (choque con SIAA)": 0,
             "vehículos": 0, "ubicaciones de vehículos": 0, "ubicaciones de empleados": 0, "novedades": 0,
             "comentarios": 0, "suscripciones a avisos": 0}
        rol, _ = Group.objects.get_or_create(name=ROL)
        empleados = {e["usuario_id"]: e for e in d["empleados_empleado"]}
        usuarios = {}  # id del Recolector -> User de SIAA
        perfil_de_empleado = {}  # id empleados_empleado -> PerfilRecoleccion
        for u in d["usuarios_usuario"]:
            doc = (u.get("identificacion") or "").strip()
            if not doc:
                continue
            existente = PerfilRecoleccion.objects.filter(documento=doc).select_related("usuario").first()
            if existente:
                usuarios[u["id"]] = existente.usuario
                r["usuarios ya existentes"] += 1
            elif User.objects.filter(username=doc).exists():
                r["usuarios omitidos (choque con SIAA)"] += 1
                self.stdout.write(self.style.WARNING(f"  {doc}: ya es usuario de SIAA, no se importó."))
                continue
            else:
                emp = empleados.get(u["id"])
                tipo = "CONDUCTOR" if u.get("es_conductor") else ("EMPLEADO" if emp or u.get("es_empleado")
                                                                    else "CIUDADANO")
                nuevo = User(username=doc, password=u["password"], first_name=u.get("first_name") or "",
                             last_name=u.get("last_name") or "", email=u.get("email") or "",
                             is_active=bool(u.get("is_active", True)), date_joined=u["date_joined"],
                             last_login=u.get("last_login"))
                nuevo.save()
                if u.get("is_staff") or u.get("is_superuser"):
                    nuevo.groups.add(rol)
                PerfilRecoleccion.objects.create(
                    usuario=nuevo, tipo=tipo, documento=doc, direccion=(emp or u).get("direccion") or "",
                    barrio=u.get("barrio") or "", municipio=u.get("municipio") or "",
                    telefono=(emp or {}).get("telefono") or u.get("telefono") or "",
                    cargo=(emp or {}).get("cargo") or "", fecha_contratacion=(emp or {}).get("fecha_contratacion"),
                    rastrear=bool((emp or {}).get("activo", True)), creado=u["date_joined"])
                usuarios[u["id"]] = nuevo
                r["usuarios nuevos"] += 1
            emp = empleados.get(u["id"])
            if emp:
                perfil_de_empleado[emp["id"]] = usuarios[u["id"]].recoleccion

        vehiculos = {}
        for v in d["vehiculos_vehiculo"]:
            conductor = usuarios.get(v["conductor_id"])
            if not conductor or Vehiculo.objects.filter(placa=v["placa"].strip().upper()).exists():
                continue
            if conductor.recoleccion.tipo != "CONDUCTOR":
                conductor.recoleccion.tipo = "CONDUCTOR"
                conductor.recoleccion.save(update_fields=["tipo"])
            vehiculos[v["id"]] = Vehiculo.objects.create(
                placa=v["placa"].strip().upper(), marca=v["marca"], modelo=v["modelo"], capacidad=v["capacidad"] or 0,
                conductor=conductor, activo=bool(v["activo"]), fecha_creacion=v["fecha_creacion"])
            r["vehículos"] += 1

        lote = [UbicacionVehiculo(vehiculo=vehiculos[h["vehiculo_id"]], latitud=h["latitud"], longitud=h["longitud"],
                                  timestamp=h["timestamp"])
                for h in d["vehiculos_historialubicacion"] if h["vehiculo_id"] in vehiculos]
        UbicacionVehiculo.objects.bulk_create(lote, batch_size=LOTE)
        r["ubicaciones de vehículos"] = len(lote)

        nuevos = {p.pk for p in perfil_de_empleado.values() if not p.ubicaciones.exists()}
        lote = [UbicacionEmpleado(perfil=perfil_de_empleado[h["empleado_id"]], latitud=h["latitud"],
                                  longitud=h["longitud"], timestamp=h["timestamp"])
                for h in d["empleados_empleadoubicacion"]
                if h["empleado_id"] in perfil_de_empleado and perfil_de_empleado[h["empleado_id"]].pk in nuevos]
        UbicacionEmpleado.objects.bulk_create(lote, batch_size=LOTE)
        r["ubicaciones de empleados"] = len(lote)

        for n in d["vehiculos_novedad"]:
            if Novedad.objects.filter(titulo=n["titulo"], fecha_creacion=n["fecha_creacion"]).exists():
                continue
            Novedad.objects.bulk_create([Novedad(  # bulk_create: no reenvía el aviso a los celulares
                titulo=n["titulo"], mensaje=n["mensaje"], imagen_url=n.get("imagen_url") or "",
                activo=bool(n["activo"]), notificar=False, fecha_creacion=n["fecha_creacion"])])
            r["novedades"] += 1

        lote = [Comentario(usuario=usuarios[c["usuario_id"]], mensaje=c["mensaje"] or "",
                           calificacion=c.get("calificacion"), fecha_creacion=c["fecha_creacion"])
                for c in d["vehiculos_comentario"] if c["usuario_id"] in usuarios
                and not Comentario.objects.filter(usuario=usuarios[c["usuario_id"]],
                                                  fecha_creacion=c["fecha_creacion"]).exists()]
        Comentario.objects.bulk_create(lote, batch_size=LOTE)
        r["comentarios"] = len(lote)

        for s in d["vehiculos_pushsubscription"]:
            if s["usuario_id"] in usuarios and s.get("activo") and not SuscripcionPush.objects.filter(
                    endpoint=s["endpoint"]).exists():
                SuscripcionPush.objects.create(usuario=usuarios[s["usuario_id"]], endpoint=s["endpoint"][:600],
                                               p256dh=s["p256dh"], auth=s["auth"],
                                               user_agent=(s.get("user_agent") or "")[:255])
                r["suscripciones a avisos"] += 1
        return r
