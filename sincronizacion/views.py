from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import redirect, render

from . import motor
from .models import Cambio, Estado


@staff_member_required
def panel(request):
    import os

    from django.conf import settings
    accion = request.POST.get("accion") if request.method == "POST" else None
    if accion == "modo" and request.user.is_superuser:
        modo = request.POST.get("modo")
        if modo in ("nube", "ambos") and not os.environ.get("DATABASE_URL"):
            messages.error(request, "Primero conecte la nube en la configuración inicial (faltan los datos de Supabase).")
            return redirect("sincronizacion:panel")
        if modo in ("nube", "local", "ambos"):
            from .models import Estado
            # la decisión queda también en la nube, para que la versión web y el ejecutable la respeten
            alias = "default" if getattr(settings, "EN_RAILWAY", False) else ("nube" if motor.hay_nube() else None)
            if alias:
                try:
                    Estado.objects.using(alias).update_or_create(clave="modo_empresa", defaults={"valor": modo})
                except Exception:  # sin internet: se publica después desde el ciclo de sincronización
                    Estado.poner("modo_empresa_pendiente", modo)
            if getattr(settings, "EN_RAILWAY", False):
                messages.success(request, "Modo guardado. " + ("La versión web queda desactivada: se trabaja solo "
                                                               "en el servidor de la oficina." if modo == "local" else
                                                               "La versión web trabaja sobre la nube."))
                return redirect("sincronizacion:panel")
            from core.entorno import poner
            from core.inicial import reiniciar_proceso
            poner({"SIAA_MODO": modo})
            messages.success(request, "Modo cambiado. SIAA se reinicia para aplicarlo; espere un minuto.")
            reiniciar_proceso()
            return redirect("login")
    if accion == "subir_todo" and request.user.is_superuser:
        n = motor.encolar_todo()
        messages.success(request, f"{n} registros se subirán a la nube en los próximos minutos.")
        return redirect("sincronizacion:panel")
    if accion == "revisado" and request.user.is_superuser:
        from .models import Conflicto
        Conflicto.objects.filter(revisado=False).update(revisado=True)
        return redirect("sincronizacion:panel")
    if request.method == "POST" and request.POST.get("accion") == "tomar":
        motor.tomar_principal()
        messages.success(request, "Este computador quedó como servidor principal. El otro dejará de enviar datos.")
        return redirect("sincronizacion:panel")
    if request.method == "POST":
        r = motor.ciclo()
        if r.get("conexion"):
            messages.success(request, f"Sincronizado: {r['enviados']} enviados, {r['recibidos']} recibidos, "
                                      f"{r['errores']} con error.")
        else:
            messages.warning(request, "No hay conexión con la nube. El sistema sigue trabajando en el servidor local.")
        return redirect("sincronizacion:panel")
    from .models import Conflicto
    modo_env = os.environ.get("SIAA_MODO", settings.SIAA_MODO)
    if getattr(settings, "EN_RAILWAY", False):
        from core.inicial import modo_empresa
        modo_env = modo_empresa()
    return render(request, "sincronizacion/panel.html", {
        "modo": "ambos" if modo_env in ("servidor", "ambos") else modo_env,
        "conflictos": Conflicto.objects.filter(revisado=False)[:100],
        "pendientes": Cambio.objects.count(), "errores": Cambio.objects.exclude(error="")[:50],
        "conexion": Estado.leer("conexion", "sin datos"), "ultimo_ok": Estado.leer("ultimo_ok"),
        "ultimo_envio": Estado.leer("ultimo_envio"), "hay_nube": motor.hay_nube()})
