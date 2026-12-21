"""Intercambio con la app Android a través de Supabase (lo ejecuta el ciclo de sincronización)."""
import hashlib
import logging

from django.contrib.auth.models import User
from django.db import connections, transaction

from sincronizacion.models import Estado

log = logging.getLogger("siaa.movil")


def _padron(periodo):
    from lecturas.services import consumo_promedio, lectura_anterior
    from suscriptores.models import Suscriptor

    from core.models import Empresa
    meses = Empresa.get().meses_promedio
    filas = []
    qs = (Suscriptor.objects.filter(estado__in=Suscriptor.ESTADOS_FACTURABLES, servicio_acueducto=True)
          .select_related("ruta", "barrio").order_by("ruta__codigo", "orden_ruta"))
    for s in qs:
        med = s.medidor_activo
        filas.append((str(periodo), s.codigo, s.nombre, s.direccion, s.barrio.nombre if s.barrio_id else "",
                      s.ruta.codigo if s.ruta_id else "", s.orden_ruta or 0, med.serial if med else None,
                      lectura_anterior(s, periodo), consumo_promedio(s, periodo, meses),
                      float(s.latitud) if s.latitud else None, float(s.longitud) if s.longitud else None))
    return filas


def publicar_padron(alias="nube", forzar=False):
    """Publica el padrón del periodo abierto si cambió desde la última vez."""
    from lecturas.models import Periodo

    import datetime
    periodo = Periodo.abierto()
    if not periodo:
        return 0
    ultimo = Estado.leer("padron_publicado")
    if not forzar and ultimo and datetime.datetime.fromisoformat(ultimo) > datetime.datetime.now() - \
            datetime.timedelta(minutes=10):
        return 0
    Estado.poner("padron_publicado", datetime.datetime.now().isoformat(timespec="seconds"))
    filas = _padron(periodo)
    huella = hashlib.sha1(repr(filas).encode()).hexdigest()
    if not forzar and Estado.leer("padron_huella") == f"{periodo}:{huella}":
        return 0
    with transaction.atomic(using=alias), connections[alias].cursor() as c:
        c.execute("delete from public.movil_padron where periodo = %s", [str(periodo)])
        c.executemany("insert into public.movil_padron (periodo, codigo, nombre, direccion, barrio, ruta, orden, "
                      "medidor, lectura_anterior, promedio, latitud, longitud) values "
                      "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", filas)
    Estado.poner("padron_huella", f"{periodo}:{huella}")
    return len(filas)


def _registrar(fila):
    """Crea o actualiza la Lectura local a partir de una lectura tomada en la app. Devuelve el resultado."""
    from lecturas.models import Lectura, Periodo
    from suscriptores.models import Suscriptor

    _id, periodo_txt, codigo, valor, novedad, obs, lat, lon, foto, tomada, email = fila
    s = Suscriptor.objects.filter(codigo=codigo).first()
    if not s:
        return f"ERROR: suscriptor {codigo} no existe"
    try:
        anio, mes = periodo_txt.split("-")
        periodo = Periodo.objects.get(anio=int(anio), mes=int(mes))
    except (ValueError, Periodo.DoesNotExist):
        return f"ERROR: periodo {periodo_txt} no existe"
    if periodo.estado != Periodo.ABIERTO:
        return f"ERROR: el periodo {periodo} ya no está abierto"
    if novedad not in dict(Lectura.NOVEDADES):
        novedad = "NORMAL"
    lec = Lectura.objects.filter(periodo=periodo, suscriptor=s).first() or Lectura(periodo=periodo, suscriptor=s)
    if lec.pk and lec.fecha_lectura and tomada and lec.fecha_lectura > tomada:
        return "IGNORADA: ya hay una lectura posterior en el sistema"
    lec.lectura_actual, lec.novedad = valor, novedad
    lec.observacion = obs or lec.observacion
    lec.latitud = round(lat, 6) if lat is not None else lec.latitud
    lec.longitud = round(lon, 6) if lon is not None else lec.longitud
    if tomada:
        lec.fecha_lectura = tomada
    if foto:
        lec.foto.name = foto  # ya está en el bucket; el servidor la trae a la carpeta local al abrirla
    lec.lector = User.objects.filter(email__iexact=email).first() if email else None
    lec.save()
    return f"OK consumo {lec.consumo_facturado} m³" + (" - requiere crítica" if lec.requiere_critica else "")


def recibir_lecturas(alias="nube"):
    n = 0
    with connections[alias].cursor() as c:
        c.execute("select id, periodo, codigo, lectura_actual, novedad, observacion, latitud, longitud, foto, "
                  "tomada_en, lector_email from public.movil_lectura where not procesada order by tomada_en limit 500")
        filas = c.fetchall()
    for fila in filas:
        try:
            with transaction.atomic():
                resultado = _registrar(fila)
        except Exception as e:  # noqa: BLE001
            resultado = f"ERROR: {e}"[:500]
        with connections[alias].cursor() as c:
            c.execute("update public.movil_lectura set procesada = true, resultado = %s, procesada_en = now() "
                      "where id = %s", [resultado, fila[0]])
        n += 1
    return n


def acceso_app(email, clave):
    """Crea o actualiza el usuario del lector en Supabase Auth (requiere SUPABASE_SERVICE_KEY en .env)."""
    import os

    import requests
    from django.conf import settings

    secreta = os.environ.get("SUPABASE_SERVICE_KEY")
    if not secreta or not settings.SUPABASE_URL:
        raise RuntimeError("Falta SUPABASE_SERVICE_KEY en .env para crear accesos a la app.")
    base = settings.SUPABASE_URL.rstrip("/") + "/auth/v1/admin/users"
    h = {"apikey": secreta, "Authorization": f"Bearer {secreta}", "Content-Type": "application/json"}
    r = requests.post(base, json={"email": email, "password": clave, "email_confirm": True}, headers=h, timeout=20)
    if r.status_code < 300:
        return "creado"
    if r.status_code in (400, 422) and "already" in r.text.lower():
        pagina = 1
        while pagina < 50:
            lista = requests.get(base, params={"page": pagina, "per_page": 200}, headers=h, timeout=20).json()
            usuarios = lista.get("users", [])
            u = next((x for x in usuarios if (x.get("email") or "").lower() == email.lower()), None)
            if u:
                requests.put(f"{base}/{u['id']}", json={"password": clave}, headers=h, timeout=20).raise_for_status()
                return "actualizado"
            if len(usuarios) < 200:
                break
            pagina += 1
    raise RuntimeError(f"Supabase rechazó el acceso: {r.status_code} {r.text[:200]}")
