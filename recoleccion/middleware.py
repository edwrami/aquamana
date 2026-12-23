"""Separación entre SIAA y la app de recolección.

- En SIAA: una cuenta de ciudadano, conductor o empleado de campo nunca entra. Si alguien inicia sesión con ella,
  SIAA cierra la sesión y le indica la dirección de la app de recolección.
- En el servicio «solo recolección»: solo entran cuentas de recolección; las de SIAA (administradores,
  funcionarios) manejan la recolección desde SIAA, no desde la app pública.
"""
from django.conf import settings
from django.contrib.auth import logout
from django.http import HttpResponse
from django.utils.html import escape


def solo_recoleccion(usuario):
    """Cuenta externa: tiene perfil de recolección y ningún rol ni permiso de SIAA."""
    if not usuario.is_authenticated or usuario.is_superuser or usuario.is_staff:
        return False
    if not hasattr(usuario, "_solo_recoleccion"):
        usuario._solo_recoleccion = (hasattr(usuario, "recoleccion") and not usuario.groups.exists()
                                     and not usuario.user_permissions.exists())
    return usuario._solo_recoleccion


def _pagina(titulo, texto, enlace=None):
    boton = (f"<p><a href='{escape(enlace)}' style='background:#198754;color:#fff;padding:10px 18px;"
             f"border-radius:6px;text-decoration:none'>Ir a la app de recolección</a></p>" if enlace else "")
    return HttpResponse("<html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'></head>"
                        "<body style='font-family:Arial;text-align:center;margin:15% 8%'>"
                        f"<h2>{escape(titulo)}</h2><p>{escape(texto)}</p>{boton}</body></html>", status=403)


class SoloRecoleccionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        u = getattr(request, "user", None)
        if u is not None and u.is_authenticated and not request.path.startswith("/static/"):
            if getattr(settings, "SIAA_SOLO_RECOLECCION", False):
                if not solo_recoleccion(u):
                    logout(request)
                    return _pagina("Esta app es solo para ciudadanos, conductores y empleados de campo",
                                   "Las cuentas de SIAA manejan la recolección desde SIAA, no desde aquí.",
                                   "/recoleccion/ingresar/")
            elif solo_recoleccion(u):
                logout(request)
                return _pagina("Esta cuenta es de la app de recolección",
                               "Con ella no se puede entrar a SIAA. Use la app de recolección para ver el camión.",
                               getattr(settings, "RECOLECCION_URL", "") or None)
        return self.get_response(request)
