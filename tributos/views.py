from decimal import Decimal

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.forms import BaseForm
from tesoreria.models import CuentaBancaria

from . import services
from .models import Establecimiento, Liquidacion


class AnioForm(BaseForm):
    anio = forms.IntegerField(label="Vigencia", min_value=2000, max_value=2100)


class IcaForm(BaseForm):
    establecimiento = forms.ModelChoiceField(queryset=Establecimiento.objects.filter(activo=True))
    anio = forms.IntegerField(label="Año gravable", min_value=2000, max_value=2100)
    ingresos_brutos = forms.DecimalField(max_digits=18, decimal_places=2, min_value=0)
    deducciones = forms.DecimalField(label="Devoluciones, exclusiones y exenciones", max_digits=18, decimal_places=2,
                                     min_value=0, initial=0)
    retenciones = forms.DecimalField(label="Retenciones y anticipos", max_digits=18, decimal_places=2, min_value=0,
                                     initial=0)


@login_required
@permission_required("tributos.add_liquidacion", raise_exception=True)
def liquidar_predial(request):
    form = AnioForm(request.POST or None, initial={"anio": timezone.localdate().year})
    if request.method == "POST" and form.is_valid():
        ok, errores = services.liquidar_predial_masivo(form.cleaned_data["anio"], request.user)
        messages.success(request, f"{ok} predios liquidados.")
        for e in errores[:10]:
            messages.warning(request, e)
        return redirect("tributos:liquidacion_lista")
    return render(request, "core/formulario.html", {"form": form, "titulo": "Liquidación masiva del impuesto predial",
                                                    "ayuda": "Liquida todos los predios activos no exentos con el "
                                                             "avalúo vigente, la tarifa por destino y las sobretasas."})


@login_required
@permission_required("tributos.add_liquidacion", raise_exception=True)
def declarar_ica(request):
    form = IcaForm(request.POST or None, initial={"anio": timezone.localdate().year - 1})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        l = services.declarar_ica(d["establecimiento"], d["anio"], d["ingresos_brutos"], d["deducciones"],
                                  d["retenciones"], request.user)
        messages.success(request, f"Declaración {l.numero} registrada.")
        return redirect("tributos:liquidacion", l.pk)
    return render(request, "core/formulario.html", {"form": form, "titulo": "Declaración de industria y comercio"})


@login_required
@permission_required("tributos.view_liquidacion", raise_exception=True)
def liquidacion(request, pk):
    l = get_object_or_404(Liquidacion.objects.select_related("predio", "establecimiento", "tercero"), pk=pk)
    hoy = timezone.localdate()
    if request.method == "POST" and request.user.has_perm("tributos.change_liquidacion"):
        try:
            r = services.pagar(l, get_object_or_404(CuentaBancaria, pk=request.POST.get("cuenta")), hoy, request.user)
            messages.success(request, f"Pago registrado con el recibo {r.numero}.")
        except services.ErrorTributo as e:
            messages.error(request, str(e))
        return redirect("tributos:liquidacion", l.pk)
    valor, descuento, intereses = services.valor_a_pagar(l, hoy)
    return render(request, "tributos/liquidacion.html", {
        "l": l, "valor": valor, "descuento": descuento, "intereses": intereses, "total_hoy": valor + intereses,
        "hoy": hoy, "cuentas": CuentaBancaria.objects.filter(activa=True), "pagos": l.pagos.select_related("recibo")})
