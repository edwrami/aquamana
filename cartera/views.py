from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, redirect, render

from core.models import Empresa
from suscriptores.models import Suscriptor

from .forms import AcuerdoForm
from .models import AcuerdoPago
from .services import ErrorCartera, amortizacion, cartera_por_edades, crear_acuerdo, morosos


@login_required
@permission_required("cartera.add_acuerdopago", raise_exception=True)
def nuevo_acuerdo(request, suscriptor_pk):
    s = get_object_or_404(Suscriptor, pk=suscriptor_pk)
    form = AcuerdoForm(request.POST or None)
    simulacion = None
    if form.is_valid():
        d = form.cleaned_data
        if "confirmar" in request.POST:
            try:
                a = crear_acuerdo(s, d["numero_cuotas"], d["tasa_interes"], d["cuota_inicial"], d["punto"],
                                  d["medio"], request.user, d["observaciones"])
                messages.success(request, f"Acuerdo {a.numero} creado.")
                return redirect("cartera:acuerdo", a.pk)
            except ErrorCartera as e:
                messages.error(request, str(e))
        financiar = s.deuda_total - d["cuota_inicial"]
        if financiar > 0:
            simulacion = amortizacion(financiar, d["numero_cuotas"], d["tasa_interes"])
    return render(request, "cartera/nuevo_acuerdo.html", {"s": s, "form": form, "simulacion": simulacion})


@login_required
@permission_required("cartera.view_acuerdopago", raise_exception=True)
def acuerdo(request, pk):
    a = get_object_or_404(AcuerdoPago.objects.select_related("suscriptor"), pk=pk)
    return render(request, "cartera/acuerdo.html", {
        "a": a, "cuotas": a.cuotas.select_related("factura"), "facturas": a.facturas.select_related("periodo")})


@login_required
@permission_required("facturacion.view_factura", raise_exception=True)
def lista_morosos(request):
    minimo = int(request.GET.get("minimo") or Empresa.get().facturas_para_suspension)
    qs = morosos(minimo)
    if request.method == "POST":
        if not request.user.has_perm("operaciones.add_ordentrabajo"):
            messages.error(request, "No tiene permiso para crear órdenes de trabajo.")
            return redirect(request.get_full_path())
        from operaciones.services import generar_suspensiones
        ids = request.POST.getlist("sel")
        n = generar_suspensiones(qs.filter(pk__in=ids), request.user)
        messages.success(request, f"Se generaron {n} órdenes de suspensión.")
        return redirect("operaciones:ordentrabajo_lista")
    return render(request, "cartera/morosos.html", {
        "morosos": qs, "minimo": minimo,
        "total": sum((m.deuda or Decimal("0") for m in qs), Decimal("0"))})


@login_required
@permission_required("facturacion.view_factura", raise_exception=True)
def edades(request):
    filas = list(cartera_por_edades())
    claves = ["corriente", "d30", "d60", "d90", "mas90", "total"]
    totales = {k: sum((f[k] or 0 for f in filas), Decimal("0")) for k in claves}
    return render(request, "cartera/edades.html", {"filas": filas, "totales": totales})
