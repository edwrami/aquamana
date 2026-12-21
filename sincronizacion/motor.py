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

EXCLUIDAS = {"django_migrations", "django_session", "django_content_type", "auth_permission", "django_admin_log",
             "sincronizacion_cambio", "sincronizacion_estado", "sqlite_sequence"}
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
                for (tabla, pk), c in ultimo.items():
                    if tabla in mapa:
                        _aplicar(mapa[tabla], pk, c.accion)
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


def ciclo():
    """Un ciclo completo: migra la nube si hace falta, envía, recibe. Devuelve un resumen."""
    from .models import Estado

    if not nube_disponible():
        Estado.poner("conexion", "sin conexion")
        return {"conexion": False}
    try:
        connections["nube"].ensure_connection()
        enviados, errores = enviar()
        recibidos = recibir()
        Estado.poner("conexion", "en linea")
        Estado.poner("ultimo_ok", datetime.datetime.now().isoformat(timespec="seconds"))
        return {"conexion": True, "enviados": enviados, "errores": errores, "recibidos": recibidos}
    except ConnectionError as e:
        Estado.poner("conexion", "sin conexion")
        log.warning("Se perdió la conexión con la nube: %s", e)
        return {"conexion": False}
    finally:
        connections["nube"].close()
