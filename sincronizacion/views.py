from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import redirect, render

from . import motor
from .models import Cambio, Estado


@staff_member_required
def panel(request):
    if request.method == "POST":
        r = motor.ciclo()
        if r.get("conexion"):
            messages.success(request, f"Sincronizado: {r['enviados']} enviados, {r['recibidos']} recibidos, "
                                      f"{r['errores']} con error.")
        else:
            messages.warning(request, "No hay conexión con la nube. El sistema sigue trabajando local.")
        return redirect("sincronizacion:panel")
    return render(request, "sincronizacion/panel.html", {
        "pendientes": Cambio.objects.count(), "errores": Cambio.objects.exclude(error="")[:50],
        "conexion": Estado.leer("conexion", "sin datos"), "ultimo_ok": Estado.leer("ultimo_ok"),
        "ultimo_envio": Estado.leer("ultimo_envio"), "hay_nube": motor.hay_nube()})
