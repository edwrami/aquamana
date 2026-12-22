import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from lecturas.models import Lectura, Periodo
from suscriptores.models import Suscriptor

from .forms import AnularForm, GenerarForm
from .models import Factura
from .services import ErrorFacturacion, anular_factura, generar_factura, generar_periodo


@login_required
@permission_required("facturacion.view_factura", raise_exception=True)
def detalle(request, pk):
    from core.alcance import aplicar
    f = get_object_or_404(aplicar(Factura.objects, request.user).select_related("suscriptor__barrio", "suscriptor__ruta", "periodo",
                                                         "lectura"), pk=pk)
    historico = list(Lectura.objects.filter(suscriptor=f.suscriptor, periodo__in=f.periodo.anteriores() |
                                            Periodo.objects.filter(pk=f.periodo_id))
                     .order_by("-periodo__anio", "-periodo__mes").select_related("periodo")[:6])
    historico.reverse()
    maximo = max([h.consumo_facturado for h in historico] + [1])
    return render(request, "facturacion/factura.html", {
        "f": f, "detalles": f.detalles.all(), "aplicaciones": f.aplicaciones.select_related("pago"),
        "historico": [(h, int(h.consumo_facturado * 100 / maximo)) for h in historico],
        "imprimir": request.GET.get("imprimir") == "1"})


@login_required
@permission_required("facturacion.add_factura", raise_exception=True)
def generar(request):
    form = GenerarForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        periodo, ruta = form.cleaned_data["periodo"], form.cleaned_data["ruta"]
        try:
            creadas, errores = generar_periodo(periodo, request.user, ruta)
        except ErrorFacturacion as e:
            messages.error(request, str(e))
            return redirect("facturacion:generar")
        messages.success(request, f"Se generaron {creadas} facturas del periodo {periodo}.")
        for e in errores[:15]:
            messages.warning(request, e)
        if len(errores) > 15:
            messages.warning(request, f"... y {len(errores) - 15} advertencias más.")
        return redirect(f"/facturacion/factura/?periodo={periodo.pk}")
    resumen = []
    for p in Periodo.objects.exclude(estado=Periodo.CERRADO).order_by("-anio", "-mes")[:4]:
        resumen.append({
            "p": p,
            "facturables": Suscriptor.objects.filter(estado__in=Suscriptor.ESTADOS_FACTURABLES).count(),
            "lecturas": p.lecturas.count(),
            "criticas": p.lecturas.filter(requiere_critica=True, critica_revisada=False).count(),
            "facturas": p.facturas.exclude(estado=Factura.ANULADA).count(),
        })
    return render(request, "facturacion/generar.html", {"form": form, "resumen": resumen})


@login_required
@permission_required("facturacion.add_factura", raise_exception=True)
@require_POST
def generar_individual(request, suscriptor_pk):
    s = get_object_or_404(Suscriptor, pk=suscriptor_pk)
    periodo = get_object_or_404(Periodo, pk=request.POST.get("periodo"))
    try:
        f = generar_factura(s, periodo, request.user)
        messages.success(request, f"Factura {f.numero} generada.")
        return redirect("facturacion:detalle", f.pk)
    except ErrorFacturacion as e:
        messages.error(request, str(e))
        return redirect("suscriptores:detalle", s.pk)


@login_required
@permission_required("facturacion.change_factura", raise_exception=True)
def anular(request, pk):
    f = get_object_or_404(Factura, pk=pk)
    form = AnularForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            anular_factura(f, form.cleaned_data["motivo"], request.user)
            messages.success(request, f"Factura {f.numero} anulada.")
        except ErrorFacturacion as e:
            messages.error(request, str(e))
        return redirect("facturacion:detalle", f.pk)
    return render(request, "core/formulario.html", {
        "form": form, "titulo": f"Anular factura {f.numero}",
        "ayuda": "Se reversa el asiento contable y se liberan cargos, cuotas y saldos a favor."})


@login_required
@permission_required("facturacion.view_factura", raise_exception=True)
def exportar(request):
    qs = Factura.objects.select_related("suscriptor", "periodo").order_by("periodo__anio", "periodo__mes", "numero")
    if request.GET.get("periodo"):
        qs = qs.filter(periodo_id=request.GET["periodo"])
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="facturas.csv"'
    resp.write("﻿")
    w = csv.writer(resp, delimiter=";")
    w.writerow(["Número", "Periodo", "Código", "Suscriptor", "Uso/estrato", "Consumo m3", "Valor mes",
                "Deuda anterior", "Total a pagar", "Saldo", "Estado", "Vence"])
    for f in qs:
        w.writerow([f.numero, f.periodo, f.suscriptor.codigo, f.suscriptor.nombre, f.suscriptor.clase_uso,
                    f.consumo_m3, f.total_mes, f.deuda_anterior, f.total_pagar, f.saldo, f.get_estado_display(),
                    f.fecha_vencimiento])
    return resp


@login_required
@permission_required("facturacion.view_factura", raise_exception=True)
def resumen_periodo(request, pk):
    p = get_object_or_404(Periodo, pk=pk)
    from .models import DetalleFactura
    conceptos = (DetalleFactura.objects.filter(factura__periodo=p).exclude(factura__estado=Factura.ANULADA)
                 .values("tipo").annotate(total=Sum("valor"), n=Count("id")).order_by("tipo"))
    nombres = dict(DetalleFactura.TIPOS)
    return render(request, "facturacion/resumen.html", {
        "p": p, "conceptos": [{**c, "nombre": nombres.get(c["tipo"], c["tipo"])} for c in conceptos],
        "totales": p.facturas.exclude(estado=Factura.ANULADA).aggregate(
            n=Count("id"), total=Sum("total_mes"), saldo=Sum("saldo"), m3=Sum("consumo_m3"))})
