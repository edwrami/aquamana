from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.forms import BaseModelForm
from suscriptores.models import Suscriptor
from tesoreria.models import CuentaBancaria

from . import services
from .models import Actuacion, ObligacionEspecial, Proceso


class ActuacionForm(BaseModelForm):
    class Meta:
        model = Actuacion
        fields = ["tipo", "fecha", "numero_acto", "descripcion", "valor", "bien", "archivo"]


@login_required
@permission_required("coactivo.view_proceso", raise_exception=True)
def proceso(request, pk):
    p = get_object_or_404(Proceso, pk=pk)
    form = ActuacionForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and request.user.has_perm("coactivo.add_actuacion") and form.is_valid():
        a = form.save(commit=False)
        a.proceso, a.usuario = p, request.user
        a.save()
        messages.success(request, "Actuación registrada.")
        return redirect("coactivo:proceso", p.pk)
    return render(request, "coactivo/proceso.html", {"p": p, "acts": p.actuaciones.all(), "form": form,
                                                     "hoy": timezone.localdate()})


@login_required
@permission_required("coactivo.view_proceso", raise_exception=True)
def documento(request, pk, tipo):
    p = get_object_or_404(Proceso, pk=pk)
    return render(request, f"coactivo/doc_{tipo}.html", {"p": p, "hoy": timezone.localdate()})


@login_required
@permission_required("coactivo.add_proceso", raise_exception=True)
def desde_suscriptor(request, pk):
    s = get_object_or_404(Suscriptor, pk=pk)
    try:
        p = services.proceso_desde_suscriptor(s, request.user)
        messages.success(request, f"Proceso {p.numero} abierto en etapa persuasiva.")
        return redirect("coactivo:proceso", p.pk)
    except services.ErrorCartera as e:
        messages.error(request, str(e))
        return redirect("suscriptores:detalle", s.pk)


class ObligacionForm(BaseModelForm):
    class Meta:
        model = ObligacionEspecial
        fields = ["tipo", "tercero", "concepto", "fecha", "vencimiento", "valor", "cuotas", "cuenta_ingreso"]


@login_required
@permission_required("coactivo.add_obligacionespecial", raise_exception=True)
def nueva_obligacion(request):
    form = ObligacionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        ob = services.crear_obligacion(form.save(commit=False), request.user)
        messages.success(request, f"Obligación {ob.numero} registrada y contabilizada.")
        return redirect("coactivo:obligacion", ob.pk)
    return render(request, "core/formulario.html", {"form": form, "titulo": "Nueva obligación (otras carteras)"})


@login_required
@permission_required("coactivo.view_obligacionespecial", raise_exception=True)
def obligacion(request, pk):
    ob = get_object_or_404(ObligacionEspecial.objects.select_related("tercero"), pk=pk)
    if request.method == "POST" and request.user.has_perm("coactivo.change_obligacionespecial"):
        try:
            valor = Decimal(request.POST.get("valor", "0").replace(",", "."))
            cb = get_object_or_404(CuentaBancaria, pk=request.POST.get("cuenta"))
            r = services.abonar(ob, valor, cb, timezone.localdate(), request.user)
            messages.success(request, f"Abono registrado con el recibo {r.numero}.")
        except (services.ErrorCartera, InvalidOperation) as e:
            messages.error(request, str(e) or "Valor inválido")
        return redirect("coactivo:obligacion", ob.pk)
    return render(request, "coactivo/obligacion.html", {"ob": ob, "abonos": ob.abonos.select_related("recibo"),
                                                        "cuentas": CuentaBancaria.objects.filter(activa=True)})
