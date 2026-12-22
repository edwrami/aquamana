from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from suscriptores.models import Suscriptor

from .forms import AnularPagoForm, PagoForm
from .models import Pago
from .services import ErrorRecaudo, anular_pago, registrar_pago


@login_required
@permission_required("recaudo.add_pago", raise_exception=True)
def registrar(request):
    inicial = {"fecha": timezone.localdate()}
    if request.GET.get("suscriptor"):
        s = Suscriptor.objects.filter(pk=request.GET["suscriptor"]).first()
        if s:
            inicial.update(buscar=s.codigo, valor=int(s.deuda_total) or None)
    form = PagoForm(request.POST or None, initial=inicial)
    from core.alcance import aplicar
    form.fields["punto"].queryset = aplicar(form.fields["punto"].queryset, request.user)
    info = None
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            pago = registrar_pago(form.suscriptor, d["valor"], d["punto"], d["medio"], d["fecha"], form.factura,
                                  d["referencia"], request.user, d["observacion"])
            messages.success(request, f"Pago registrado. Recibo {pago.numero}.")
            return redirect("recaudo:recibo", pago.pk)
        except ErrorRecaudo as e:
            messages.error(request, str(e))
    if form.is_bound and hasattr(form, "suscriptor"):
        info = form.suscriptor
    return render(request, "recaudo/registrar.html", {"form": form, "info": info})


@login_required
@permission_required("recaudo.view_pago", raise_exception=True)
def recibo(request, pk):
    from core.alcance import aplicar
    p = get_object_or_404(aplicar(Pago.objects.select_related("suscriptor", "punto"), request.user), pk=pk)
    return render(request, "recaudo/recibo.html", {"p": p, "aplicaciones": p.aplicaciones.select_related("factura__periodo")})


@login_required
@permission_required("recaudo.change_pago", raise_exception=True)
def anular(request, pk):
    p = get_object_or_404(Pago, pk=pk)
    form = AnularPagoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            anular_pago(p, form.cleaned_data["motivo"], request.user)
            messages.success(request, f"Recibo {p.numero} anulado.")
        except ErrorRecaudo as e:
            messages.error(request, str(e))
        return redirect("recaudo:recibo", p.pk)
    return render(request, "core/formulario.html", {
        "form": form, "titulo": f"Anular recibo {p.numero}",
        "ayuda": "Se restituyen los saldos de las facturas y se reversa el asiento contable."})


@login_required
@permission_required("recaudo.view_pago", raise_exception=True)
def cuadre_caja(request):
    fecha = request.GET.get("fecha") or timezone.localdate().isoformat()
    pagos = Pago.objects.filter(fecha=fecha, estado=Pago.APLICADO)
    return render(request, "recaudo/cuadre.html", {
        "fecha": fecha,
        "por_punto": pagos.values("punto__nombre", "medio").annotate(n=Count("id"), total=Sum("valor"))
                          .order_by("punto__nombre", "medio"),
        "total": pagos.aggregate(t=Sum("valor"), n=Count("id")),
        "pagos": pagos.select_related("suscriptor", "punto", "registrado_por")})
