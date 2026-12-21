from django.conf import settings


def estado(request):
    if settings.SIAA_MODO != "servidor" or not request.user.is_authenticated:
        return {}
    try:
        from .models import Cambio, Estado
        return {"sync": {"pendientes": Cambio.objects.count(), "conexion": Estado.leer("conexion", "sin datos"),
                         "ultimo_ok": Estado.leer("ultimo_ok", "")}}
    except Exception:  # tablas aún no creadas
        return {}
