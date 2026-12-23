"""URLs del servicio «solo recolección» (SIAA_SOLO_RECOLECCION=1): la dirección pública del Recolector.

Aquí no existe ninguna pantalla de SIAA: solo la app de ciudadanos, conductores y empleados, con las mismas
direcciones de antes (/vehiculos/mapa/, /usuarios/login/, /sw.js...) para que las apps instaladas en los
celulares y sus avisos sigan funcionando.
"""
from django.http import Http404
from django.urls import include, path
from django.views.generic import RedirectView

from . import android, views
from .urls import comunes, publico


def a(nombre):
    return RedirectView.as_view(pattern_name=f"recoleccion:{nombre}", query_string=True)


def archivo_publico(request, ruta):
    """Solo las imágenes de las novedades; ningún otro archivo de SIAA."""
    if not ruta.startswith("recoleccion/novedades/") or ".." in ruta:
        raise Http404
    from core.views import archivo
    return archivo(request, ruta)


urlpatterns = [
    path("recoleccion/", include((publico + comunes, "recoleccion"))),
    path("sw.js", views.service_worker, name="service_worker"),
    path("manifest.webmanifest", views.manifest, name="manifest_raiz"),
    path("archivos/<path:ruta>", archivo_publico, name="archivo"),
    path(".well-known/assetlinks.json", android.assetlinks, name="assetlinks"),
    # direcciones de la app anterior
    path("", a("inicio")),
    path("vehiculos/mapa/", a("mapa")),
    path("usuarios/login/", a("ingresar")),
    path("usuarios/registro/", a("registro")),
    path("usuarios/logout/", a("salir")),
    path("empleados/login/", a("ingresar")),
    path("perfil/", a("perfil")),
]
