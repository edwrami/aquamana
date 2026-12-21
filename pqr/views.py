from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import RespuestaForm
from .models import PQR


@login_required
@permission_required("pqr.view_pqr", raise_exception=True)
def detalle(request, pk):
    p = get_object_or_404(PQR.objects.select_related("suscriptor", "factura", "responsable"), pk=pk)
    form = RespuestaForm(request.POST or None, instance=p)
    if request.method == "POST":
        if not request.user.has_perm("pqr.change_pqr"):
            messages.error(request, "No tiene permiso para responder PQR.")
        elif form.is_valid():
            p = form.save(commit=False)
            if p.estado in ("RESPONDIDA", "CERRADA") and not p.fecha_respuesta:
                p.fecha_respuesta = timezone.now()
            if not p.responsable:
                p.responsable = request.user
            p.save()
            messages.success(request, "PQR actualizada.")
            return redirect("pqr:detalle", p.pk)
    return render(request, "pqr/detalle.html", {"p": p, "form": form, "ordenes": p.ordenes.all()})


@login_required
@permission_required("operaciones.add_ordentrabajo", raise_exception=True)
@require_POST
def generar_orden(request, pk):
    from operaciones.models import OrdenTrabajo
    p = get_object_or_404(PQR, pk=pk)
    tipo = request.POST.get("tipo", "REVISION")
    o = OrdenTrabajo.objects.create(
        tipo=tipo, suscriptor=p.suscriptor, pqr=p,
        direccion=p.suscriptor.direccion if p.suscriptor else p.direccion,
        descripcion=f"Generada desde {p.radicado}: {p.descripcion[:400]}", creada_por=request.user)
    if p.estado == "RADICADA":
        p.estado = "EN_TRAMITE"
        p.save(update_fields=["estado"])
    messages.success(request, f"Orden {o.numero} creada.")
    return redirect("operaciones:detalle", o.pk)
