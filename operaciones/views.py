from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import EjecutarForm, MaterialOrdenForm
from .models import OrdenTrabajo
from .services import ErrorOperacion, ejecutar_orden


@login_required
@permission_required("operaciones.view_ordentrabajo", raise_exception=True)
def detalle(request, pk):
    o = get_object_or_404(OrdenTrabajo.objects.select_related("suscriptor", "tecnico", "pqr"), pk=pk)
    form_mat = MaterialOrdenForm(request.POST or None)
    if request.method == "POST":
        if not request.user.has_perm("almacen.add_documentoalmacen"):
            messages.error(request, "No tiene permiso para sacar materiales del almacén.")
        elif form_mat.is_valid():
            from almacen.services import salida_a_orden
            try:
                doc = salida_a_orden(o, form_mat.cleaned_data["material"], form_mat.cleaned_data["cantidad"],
                                     request.user)
                messages.success(request, f"Material entregado con la salida de almacén {doc.numero}.")
            except Exception as e:  # existencia insuficiente, periodo cerrado...
                messages.error(request, "; ".join(getattr(e, "messages", None) or [str(e)]))
            return redirect("operaciones:detalle", o.pk)
    return render(request, "operaciones/detalle.html", {
        "o": o, "materiales": o.materiales.select_related("material"), "form_mat": form_mat,
        "cargos": o.cargos.all()})


@login_required
@permission_required("operaciones.change_ordentrabajo", raise_exception=True)
def ejecutar(request, pk):
    o = get_object_or_404(OrdenTrabajo, pk=pk)
    inicial = {"fecha_ejecucion": timezone.localtime().strftime("%Y-%m-%dT%H:%M"), "valor_cobro": o.valor_cobro}
    if o.tipo in ("RECONEXION", "REINSTALACION") and not o.valor_cobro:
        from core.models import Empresa
        inicial["valor_cobro"] = Empresa.get().valor_reconexion
    form = EjecutarForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            ejecutar_orden(o, d["informe"], d["fecha_ejecucion"], d["valor_cobro"], d["medidor"],
                           d["lectura_inicial"], request.user)
            messages.success(request, f"Orden {o.numero} ejecutada.")
            return redirect("operaciones:detalle", o.pk)
        except ErrorOperacion as e:
            messages.error(request, str(e))
    return render(request, "core/formulario.html", {
        "form": form, "titulo": f"Ejecutar {o}",
        "ayuda": "Al ejecutar: suspensión/corte/reconexión cambian el estado del suscriptor; "
                 "instalación/cambio de medidor actualiza el parque de medidores; "
                 "el valor a cobrar se incluye en la próxima factura."})
