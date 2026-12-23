"""Motor de sincronización servidor local → Supabase.

- Disparadores SQLite (AFTER INSERT/UPDATE/DELETE) registran cada cambio en sincronizacion_cambio, incluso los
  hechos con UPDATE masivos que no pasan por save().
- enviar(): toma los cambios en orden, lee la fila actual en la base local y la copia (upsert) o la borra en la
  nube, en una transacción. Las llaves foráneas de PostgreSQL creadas por Django son diferidas, así que el orden
  dentro del lote no importa. Si el lote falla se procesa fila por fila y la que falle queda marcada con su
  error para reintentarse en el siguiente ciclo.
- Los tipos de contenido y permisos no se copian (cada base los crea al migrar): las tablas que los referencian
  se traducen por su llave natural.
- Las entradas desde la nube (lecturas de la app Android) se reciben con las funciones registradas en
  ENTRADAS.
"""
import datetime
import logging
import socket

from django.apps import apps
from django.conf import settings
from django.db import connections, transaction
from django.db.utils import DatabaseError, InterfaceError, OperationalError

log = logging.getLogger("siaa.sincronizacion")

OFFSET_LOCAL = 1_000_000_000  # los registros nuevos del servidor local se numeran desde aquí; los de la nube, debajo
EXCLUIDAS = {"core_respaldocompleto", "core_configuracionrespaldo", "core_consecutivo", "core_bloqueconsecutivo", "sincronizacion_conflicto", "sincronizacion_cambio_nube",
             "django_migrations", "django_session", "django_content_type", "auth_permission", "django_admin_log",
             "sincronizacion_cambio", "sincronizacion_estado", "sqlite_sequence",
             "recoleccion_ubicacionciudadano"}  # posición de cada ciudadano: privada y cambia cada 15 s
ENTRADAS = []  # funciones f(alias_nube) -> int que traen datos desde la nube (registradas por otras apps)
LOTE = 300


def hay_nube():
    return "nube" in settings.DATABASES


def nube_disponible(timeout=4):
    """Comprueba rápido si se alcanza el servidor de Supabase antes de intentar conectar."""
    if not hay_nube():
        return False
    cfg = settings.DATABASES["nube"]
    try:
        with socket.create_connection((cfg["HOST"], int(cfg.get("PORT") or 5432)), timeout=timeout):
            return True
    except OSError:
        return False


def _modelos_por_tabla():
    return {m._meta.db_table: m for m in apps.get_models(include_auto_created=True) if not m._meta.proxy}


def tablas_sincronizables():
    with connections["default"].cursor() as c:
        tablas = connections["default"].introspection.table_names(c)
    mapa = _modelos_por_tabla()
    return [t for t in tablas if t not in EXCLUIDAS and t in mapa]


def instalar_disparadores():
    """Crea (o recrea) los disparadores en la base local SQLite."""
    conn = connections["default"]
    if conn.vendor != "sqlite":
        return 0
    quitar_disparadores()
    mapa = _modelos_por_tabla()
    n = 0
    with conn.cursor() as c:
        for tabla in tablas_sincronizables():
            pk = mapa[tabla]._meta.pk.column
            for evento, fila, acc in (("INSERT", "NEW", "U"), ("UPDATE", "NEW", "U"), ("DELETE", "OLD", "D")):
                nombre = f"sync_{tabla}_{evento.lower()}"
                c.execute(f'DROP TRIGGER IF EXISTS "{nombre}"')
                c.execute(f'CREATE TRIGGER "{nombre}" AFTER {evento} ON "{tabla}" BEGIN '
                          f"INSERT INTO sincronizacion_cambio (tabla, registro, accion, creado, intentos, error) "
                          f"VALUES ('{tabla}', {fila}.\"{pk}\", '{acc}', datetime('now'), 0, ''); END")
                n += 1
    return n


def ajustar_numeracion_local():
    """Hace que cada tabla local numere sus registros nuevos desde OFFSET_LOCAL (no chocan con los de la nube)."""
    conn = connections["default"]
    if conn.vendor != "sqlite":
        return
    with conn.cursor() as c:
        for tabla in tablas_sincronizables():
            c.execute("SELECT seq FROM sqlite_sequence WHERE name=%s", [tabla])
            fila = c.fetchone()
            if fila is None:
                c.execute("INSERT INTO sqlite_sequence (name, seq) VALUES (%s, %s)", [tabla, OFFSET_LOCAL])
            elif fila[0] < OFFSET_LOCAL:
                c.execute("UPDATE sqlite_sequence SET seq=%s WHERE name=%s", [OFFSET_LOCAL, tabla])


SQL_NUBE = r"""
create table if not exists public.sincronizacion_cambio_nube (
    id bigserial primary key, tabla text not null, registro text not null, accion char(1) not null,
    origen text not null default '', creado timestamptz not null default now());
alter table public.sincronizacion_cambio_nube enable row level security;
create or replace function public.siaa_registrar_cambio() returns trigger language plpgsql security definer as $$
declare v text;
begin
  if TG_OP = 'DELETE' then execute format('select ($1).%I::text', TG_ARGV[0]) using OLD into v;
  else execute format('select ($1).%I::text', TG_ARGV[0]) using NEW into v; end if;
  insert into public.sincronizacion_cambio_nube (tabla, registro, accion, origen)
  values (TG_TABLE_NAME, v, case when TG_OP = 'DELETE' then 'D' else 'U' end,
          coalesce(current_setting('siaa.origen', true), ''));
  return null;
end $$;
"""


def instalar_disparadores_nube():
    """Registra en la nube cada cambio hecho allá (por SIAA en la nube, otra sede o a mano) para bajarlo."""
    mapa = _modelos_por_tabla()
    n = 0
    with connections["nube"].cursor() as c:
        c.execute(SQL_NUBE)
        c.execute("select tablename from pg_tables where schemaname='public'")
        existentes = {r[0] for r in c.fetchall()}
        for tabla in tablas_sincronizables():
            if tabla not in existentes:
                continue
            pk = mapa[tabla]._meta.pk.column
            c.execute(f'drop trigger if exists siaa_cambio on public."{tabla}"')
            c.execute(f'create trigger siaa_cambio after insert or update or delete on public."{tabla}" '
                      f"for each row execute function public.siaa_registrar_cambio('{pk}')")
            n += 1
    from .models import Estado
    if not Estado.leer("cursor_nube"):
        with connections["nube"].cursor() as c:
            c.execute("select coalesce(max(id), 0) from public.sincronizacion_cambio_nube")
            Estado.poner("cursor_nube", c.fetchone()[0])
    return n


def preparar_ambos():
    """Deja listas las dos bases para sincronizar en los dos sentidos (se puede repetir sin problema)."""
    from .models import Estado
    ajustar_numeracion_local()
    version = str(len(tablas_sincronizables()))
    if Estado.leer("disparadores_nube") != version:
        instalar_disparadores_nube()
        Estado.poner("disparadores_nube", version)


def _corregir_secuencias_nube(tablas):
    """Tras insertar con número explícito, la nube debe seguir numerando por encima de lo que ya existe (y por
    debajo del rango local)."""
    mapa = _modelos_por_tabla()
    with connections["nube"].cursor() as c:
        for t in tablas:
            m = mapa.get(t)
            if not m or not m._meta.pk.get_internal_type().endswith("AutoField"):
                continue
            col = m._meta.pk.column
            c.execute(f"select pg_get_serial_sequence('public.\"{t}\"', '{col}')")
            seq = c.fetchone()[0]
            if seq:
                c.execute(f'select setval(%s, greatest(coalesce((select max("{col}") from public."{t}" '
                          f'where "{col}" < %s), 0), 1))', [seq, OFFSET_LOCAL])


def quitar_disparadores():
    conn = connections["default"]
    if conn.vendor != "sqlite":
        return
    with conn.cursor() as c:
        c.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'sync_%'")
        for (nombre,) in c.fetchall():
            c.execute(f'DROP TRIGGER IF EXISTS "{nombre}"')


# -------------------------------------------------------------------------------------- traducción de permisos
def _permiso_nube(perm_id_local):
    from django.contrib.auth.models import Permission

    p = Permission.objects.using("default").select_related("content_type").filter(pk=perm_id_local).first()
    if not p:
        return None
    q = Permission.objects.using("nube").filter(codename=p.codename, content_type__app_label=p.content_type.app_label,
                                                content_type__model=p.content_type.model).first()
    return q.pk if q else None


def _valores(obj, modelo):
    datos = {f.attname: getattr(obj, f.attname) for f in modelo._meta.concrete_fields if not f.primary_key}
    if modelo._meta.db_table in ("auth_group_permissions", "auth_user_user_permissions"):
        datos["permission_id"] = _permiso_nube(datos["permission_id"])
    return datos


def _aplicar(modelo, pk, accion):
    mgr = modelo._base_manager
    if accion == "D":
        # borrado directo: los hijos llegan como sus propios cambios D (la cascada ya ocurrió en la base local)
        mgr.using("nube").filter(pk=pk)._raw_delete("nube")
        return
    obj = mgr.using("default").filter(pk=pk).first()
    if obj is None:  # se borró después: el cambio D posterior lo eliminará
        modelo._base_manager.using("nube").filter(pk=pk)._raw_delete("nube")
        return
    datos = _valores(obj, modelo)
    if "permission_id" in datos and datos["permission_id"] is None:
        return  # permiso aún no existe en la nube (falta migrar allá): se omite
    if not mgr.using("nube").filter(pk=pk).update(**datos):
        nuevo = modelo(pk=obj.pk, **datos)
        modelo._base_manager.using("nube").bulk_create([nuevo])


def _marcar_origen():
    """Lo que este servidor sube queda marcado con su identificador, para no volver a bajarlo."""
    with connections["nube"].cursor() as c:
        c.execute("select set_config('siaa.origen', %s, true)", [id_servidor()])


def _permiso_local(perm_id_nube):
    from django.contrib.auth.models import Permission
    p = Permission.objects.using("nube").select_related("content_type").filter(pk=perm_id_nube).first()
    if not p:
        return None
    q = Permission.objects.using("default").filter(codename=p.codename, content_type__app_label=p.content_type.app_label,
                                                   content_type__model=p.content_type.model).first()
    return q.pk if q else None


def _bajar_fila(modelo, pk, accion):
    mgr = modelo._base_manager
    if accion == "D":
        mgr.using("default").filter(pk=pk)._raw_delete("default")
        return
    obj = mgr.using("nube").filter(pk=pk).first()
    if obj is None:
        mgr.using("default").filter(pk=pk)._raw_delete("default")
        return
    datos = {f.attname: getattr(obj, f.attname) for f in modelo._meta.concrete_fields if not f.primary_key}
    if modelo._meta.db_table in ("auth_group_permissions", "auth_user_user_permissions"):
        datos["permission_id"] = _permiso_local(datos["permission_id"])
        if datos["permission_id"] is None:
            return
    if not mgr.using("default").filter(pk=pk).update(**datos):
        mgr.using("default").bulk_create([modelo(pk=obj.pk, **datos)])


def bajar(max_cambios=2000):
    """Trae a la base local los cambios hechos en la nube por otros (no los que subió este servidor).
    Si un mismo registro también cambió aquí y aún no se ha subido, gana el cambio más reciente y queda anotado
    como conflicto para que el administrador lo revise."""
    from .models import Cambio, Conflicto, Estado

    cursor_nube = int(Estado.leer("cursor_nube", "0") or 0)
    with connections["nube"].cursor() as c:
        c.execute("select now()")
        desfase = c.fetchone()[0] - datetime.datetime.now(datetime.timezone.utc)  # reloj nube − reloj local
        c.execute("select id, tabla, registro, accion, creado from public.sincronizacion_cambio_nube "
                  "where id > %s and origen <> %s order by id limit %s", [cursor_nube, id_servidor(), max_cambios])
        filas = c.fetchall()
    if not filas:
        # avanza el cursor sobre los cambios propios para no releerlos
        with connections["nube"].cursor() as c:
            c.execute("select coalesce(max(id), %s) from public.sincronizacion_cambio_nube", [cursor_nube])
            Estado.poner("cursor_nube", c.fetchone()[0])
        return 0
    mapa = _modelos_por_tabla()
    ultimo = {}
    for fid, tabla, registro, accion, creado in filas:
        ultimo[(tabla, registro)] = (accion, creado)
    aplicados = 0
    with transaction.atomic(using="default"):
        marca = Cambio.objects.order_by("-id").values_list("id", flat=True).first() or 0
        for (tabla, registro), (accion, creado) in ultimo.items():
            modelo = mapa.get(tabla)
            if not modelo or tabla in EXCLUIDAS:
                continue
            local = Cambio.objects.filter(tabla=tabla, registro=registro, id__lte=marca).order_by("-id").first()
            if local:
                from django.utils import timezone
                local_ts = local.creado if timezone.is_aware(local.creado) else \
                    timezone.make_aware(local.creado, datetime.timezone.utc)  # SQLite guarda en UTC
                if local_ts + desfase >= creado:
                    Conflicto.objects.create(tabla=tabla, registro=registro, ganador="LOCAL",
                                             detalle="Se modificó en los dos lados; se conservó el cambio local.")
                    continue
                Conflicto.objects.create(tabla=tabla, registro=registro, ganador="NUBE",
                                         detalle="Se modificó en los dos lados; se conservó el cambio de la nube.")
                Cambio.objects.filter(tabla=tabla, registro=registro, id__lte=marca).delete()
            _bajar_fila(modelo, registro, accion)
            aplicados += 1
        # lo que acaban de registrar los disparadores locales al aplicar no debe volver a subir
        Cambio.objects.filter(id__gt=marca).delete()
    Estado.poner("cursor_nube", filas[-1][0])
    return aplicados


def enviar(max_lotes=50):
    """Envía los cambios pendientes. Devuelve (enviados, con_error)."""
    from .models import Cambio, Estado

    mapa = _modelos_por_tabla()
    enviados = errores = 0
    for _ in range(max_lotes):
        lote = list(Cambio.objects.using("default").filter(intentos__lt=20).order_by("id")[:LOTE])
        if not lote:
            break
        # el último cambio de cada fila decide; se conserva el orden de aparición
        ultimo = {}
        for c in lote:
            ultimo[(c.tabla, c.registro)] = c
        try:
            with transaction.atomic(using="nube"):
                _marcar_origen()
                for (tabla, pk), c in ultimo.items():
                    if tabla in mapa:
                        _aplicar(mapa[tabla], pk, c.accion)
                _corregir_secuencias_nube({t for t, _ in ultimo})
            Cambio.objects.using("default").filter(id__in=[c.id for c in lote]).delete()
            enviados += len(lote)
        except (OperationalError, InterfaceError) as e:
            raise ConnectionError(str(e)) from e
        except DatabaseError:
            # un registro problemático: se procesa uno por uno para aislarlo
            for (tabla, pk), c in ultimo.items():
                ids = [x.id for x in lote if (x.tabla, x.registro) == (tabla, pk)]
                try:
                    with transaction.atomic(using="nube"):
                        _marcar_origen()
                        if tabla in mapa:
                            _aplicar(mapa[tabla], pk, c.accion)
                    Cambio.objects.using("default").filter(id__in=ids).delete()
                    enviados += len(ids)
                except (OperationalError, InterfaceError) as e:
                    raise ConnectionError(str(e)) from e
                except Exception as e:  # noqa: BLE001
                    errores += 1
                    Cambio.objects.using("default").filter(id__in=ids).update(intentos=c.intentos + 1,
                                                                              error=str(e)[:1000])
            break  # el siguiente ciclo reintenta los que fallaron
    Estado.poner("ultimo_envio", datetime.datetime.now().isoformat(timespec="seconds"))
    return enviados, errores


def recibir():
    total = 0
    for f in ENTRADAS:
        try:
            total += f("nube") or 0
        except (OperationalError, InterfaceError) as e:
            raise ConnectionError(str(e)) from e
        except Exception as e:  # noqa: BLE001
            log.exception("Error recibiendo datos de la nube con %s: %s", getattr(f, "__name__", f), e)
    return total


def encolar_todo():
    """Marca todas las filas locales para enviarlas (primera subida o reparación)."""
    from .models import Cambio

    mapa = _modelos_por_tabla()
    n = 0
    for tabla in tablas_sincronizables():
        m = mapa[tabla]
        pks = list(m._base_manager.using("default").values_list("pk", flat=True))
        Cambio.objects.using("default").bulk_create([Cambio(tabla=tabla, registro=str(pk), accion="U") for pk in pks],
                                                     batch_size=1000)
        n += len(pks)
    return n


def id_servidor():
    """Identificador único de esta instalación (se crea la primera vez)."""
    import uuid

    from .models import Estado
    actual = Estado.leer("id_servidor")
    if not actual:
        actual = uuid.uuid4().hex
        Estado.poner("id_servidor", actual)
    return actual


def servidor_principal_nube():
    from .models import Estado
    e = Estado.objects.using("nube").filter(clave="servidor_principal").first()
    return e.valor if e else ""


def tomar_principal():
    """Registra esta instalación como el único servidor que escribe en la nube."""
    from .models import Estado
    Estado.objects.using("nube").update_or_create(clave="servidor_principal", defaults={"valor": id_servidor()})


def _reponer_bloques():
    """Mantiene números reservados para que la oficina pueda numerar aunque se caiga internet."""
    from core.models import BloqueConsecutivo, Consecutivo
    claves = set(BloqueConsecutivo.objects.values_list("clave", flat=True))
    claves |= {c for c in Consecutivo.objects.using("nube").values_list("clave", flat=True) if not c.startswith("LOCAL:")}
    for clave in claves:
        if BloqueConsecutivo.disponibles(clave) < BloqueConsecutivo.TAMANO // 2:
            BloqueConsecutivo.reservar(clave)


def ciclo():
    """Un ciclo completo: envía los cambios, recibe lecturas y documentos. Devuelve un resumen.

    Solo un servidor puede escribir en la nube: si otra instalación ya está registrada como principal, este
    servidor no envía nada (así no se duplica ni se pisa información) y avisa en pantalla."""
    from .models import Estado

    if not nube_disponible():
        Estado.poner("conexion", "sin conexion")
        return {"conexion": False}
    try:
        connections["nube"].ensure_connection()
        principal = servidor_principal_nube()
        if not principal:
            tomar_principal()
        elif principal != id_servidor():
            Estado.poner("conexion", "bloqueado")
            return {"conexion": True, "bloqueado": True, "enviados": 0, "errores": 0, "recibidos": 0}
        preparar_ambos()
        pendiente = Estado.leer("modo_empresa_pendiente")
        if pendiente:
            Estado.objects.using("nube").update_or_create(clave="modo_empresa", defaults={"valor": pendiente})
            Estado.objects.filter(clave="modo_empresa_pendiente").delete()
        bajados = bajar()  # primero se baja: así se comparan los cambios hechos en los dos lados antes de subir
        enviados, errores = enviar()
        _reponer_bloques()
        recibidos = recibir() + bajados
        Estado.poner("conexion", "en linea")
        Estado.poner("ultimo_ok", datetime.datetime.now().isoformat(timespec="seconds"))
        return {"conexion": True, "enviados": enviados, "errores": errores, "recibidos": recibidos}
    except ConnectionError as e:
        Estado.poner("conexion", "sin conexion")
        log.warning("Se perdió la conexión con la nube: %s", e)
        return {"conexion": False}
    finally:
        connections["nube"].close()


def reemplazar_nube_con_local():
    """Tras restaurar un respaldo total: la nube queda idéntica a la oficina (borra allá lo que no existe aquí y
    vuelve a subir todo)."""
    mapa = _modelos_por_tabla()
    with transaction.atomic(using="nube"):
        _marcar_origen()
        for tabla in tablas_sincronizables():
            m = mapa[tabla]
            locales = set(m._base_manager.using("default").values_list("pk", flat=True))
            sobran = [pk for pk in m._base_manager.using("nube").values_list("pk", flat=True) if pk not in locales]
            for i in range(0, len(sobran), 500):
                m._base_manager.using("nube").filter(pk__in=sobran[i:i + 500])._raw_delete("nube")
    with connections["nube"].cursor() as c:
        c.execute("select coalesce(max(id), 0) from public.sincronizacion_cambio_nube")
        from .models import Estado
        Estado.poner("cursor_nube", c.fetchone()[0])
    return encolar_todo()
