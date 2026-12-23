from django.conf import settings


def app(request):
    """Contador de avisos sin leer para el menú de la app (solo en el servicio «solo recolección»)."""
    if not getattr(settings, "SIAA_SOLO_RECOLECCION", False) or not request.user.is_authenticated:
        return {}
    from .models import Notificacion
    return {"avisos_sin_leer": Notificacion.objects.filter(usuario=request.user, leida=False).count()}
