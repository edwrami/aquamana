"""Auditoría automática de cambios. El middleware guarda el usuario de la petición; las señales registran
cada creación, modificación y borrado de los modelos del sistema."""
import contextvars
import datetime
import decimal
import uuid

from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

_usuario = contextvars.ContextVar("siaa_usuario", default=None)
_ip = contextvars.ContextVar("siaa_ip", default="")
APPS = {"core", "suscriptores", "tarifas", "lecturas", "facturacion", "recaudo", "cartera", "pqr", "operaciones",
        "contabilidad", "almacen", "tesoreria", "presupuesto", "auth", "aseo", "documental", "nomina", "talento",
        "coactivo", "tributos", "planeacion"}
OMITIR = {"Auditoria", "Consecutivo", "Session", "Cambio", "Estado"}


class AuditoriaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        t1 = _usuario.set(user.get_username() if user and user.is_authenticated else "")
        t2 = _ip.set(request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR", ""))[:45])
        try:
            return self.get_response(request)
        finally:
            _usuario.reset(t1)
            _ip.reset(t2)


def _json(v):
    if isinstance(v, (datetime.date, datetime.datetime, datetime.time, decimal.Decimal, uuid.UUID)):
        return str(v)
    if isinstance(v, (bytes, memoryview)):
        return None
    if hasattr(v, "name") and hasattr(v, "url"):  # archivos
        return str(v.name or "")
    return v


def _datos(instance):
    return {f.attname: _json(getattr(instance, f.attname)) for f in instance._meta.concrete_fields
            if f.name not in ("password",)}


def _registrar(instance, accion):
    meta = instance._meta
    if meta.app_label not in APPS or meta.object_name in OMITIR:
        return
    if _usuario.get() is None:  # procesos sin petición web (comandos, sincronización)
        usuario = "sistema"
    else:
        usuario = _usuario.get() or "anónimo"
    from .models import Auditoria
    try:
        Auditoria.objects.create(usuario=usuario, ip=_ip.get(), accion=accion,
                                 modelo=f"{meta.app_label}.{meta.object_name}", objeto_id=str(instance.pk),
                                 descripcion=str(instance)[:255], datos=_datos(instance) if accion != "B" else {})
    except Exception:  # la auditoría nunca debe impedir la operación
        pass


@receiver(post_save)
def _guardado(sender, instance, created, raw=False, **kwargs):
    if not raw:
        _registrar(instance, "C" if created else "M")


@receiver(post_delete)
def _borrado(sender, instance, **kwargs):
    _registrar(instance, "B")


@receiver(user_logged_in)
def _ingreso(sender, request, user, **kwargs):
    from .models import Auditoria
    Auditoria.objects.create(usuario=user.get_username(), accion="I", modelo="auth.User", objeto_id=str(user.pk),
                             ip=request.META.get("REMOTE_ADDR", "")[:45], descripcion="Inicio de sesión")


@receiver(user_logged_out)
def _salida(sender, request, user, **kwargs):
    if user:
        from .models import Auditoria
        Auditoria.objects.create(usuario=user.get_username(), accion="S", modelo="auth.User",
                                 objeto_id=str(user.pk), ip=request.META.get("REMOTE_ADDR", "")[:45],
                                 descripcion="Cierre de sesión")
