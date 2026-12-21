"""Panel gerencial: indicadores de todas las áreas para la toma de decisiones."""
import datetime
from decimal import Decimal

from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import F, Sum
from django.shortcuts import render
from django.utils import timezone

CERO = Decimal("0")


def _pct(a, b):
    return (Decimal(a) * 100 / Decimal(b)).quantize(Decimal("0.1")) if b else CERO


@login_required
@permission_required("core.view_empresa", raise_exception=True)
def gerencia(request):
    from contabilidad.services import saldo_cuenta
    from documental.models import Radicado
    from facturacion.models import Factura
    from lecturas.models import Periodo
    from operaciones.models import Material
    from pqr.models import PQR
    from presupuesto import services as ppto
    from recaudo.models import Pago
    from suscriptores.models import Suscriptor
    from tesoreria.models import CuentaBancaria, CuentaPorPagar

    hoy = timezone.localdate()
    ini_mes = hoy.replace(day=1)
    k = {}
    # Comercial
    k["suscriptores"] = Suscriptor.objects.filter(estado__in=Suscriptor.ESTADOS_FACTURABLES).count()
    k["suspendidos"] = Suscriptor.objects.filter(estado__in=["SUSPENDIDO", "CORTADO"]).count()
    periodo = Periodo.objects.exclude(facturas=None).order_by("-anio", "-mes").first()
    if periodo:
        facts = Factura.objects.filter(periodo=periodo).exclude(estado="ANULADA")
        k["periodo"] = str(periodo)
        k["facturado"] = facts.aggregate(t=Sum("total_mes"))["t"] or CERO
        k["recaudado_periodo"] = k["facturado"] - (facts.aggregate(t=Sum("saldo"))["t"] or CERO)
        k["eficiencia"] = _pct(k["recaudado_periodo"], k["facturado"])
    k["recaudo_mes"] = Pago.objects.filter(fecha__gte=ini_mes, estado="APLICADO").aggregate(t=Sum("valor"))["t"] or CERO
    pend = Factura.objects.filter(saldo__gt=0).exclude(estado__in=["ANULADA", "FINANCIADA"])
    k["cartera"] = pend.aggregate(t=Sum("saldo"))["t"] or CERO
    k["cartera_90"] = pend.filter(fecha_vencimiento__lt=hoy - datetime.timedelta(days=90)).aggregate(
        t=Sum("saldo"))["t"] or CERO
    # Atención y correspondencia
    k["pqr_abiertas"] = PQR.objects.exclude(estado__in=["RESPONDIDA", "CERRADA"]).count()
    k["pqr_vencidas"] = PQR.objects.exclude(estado__in=["RESPONDIDA", "CERRADA"]).filter(
        fecha_vencimiento__lt=hoy).count()
    k["radicados_vencidos"] = Radicado.objects.filter(estado__in=["RADICADO", "ASIGNADO", "EN_TRAMITE"],
                                                      vencimiento__lt=hoy).count()
    # Financiero
    k["bancos"] = sum((saldo_cuenta(cb.cuenta_contable.codigo, hasta=hoy, naturaleza="D")
                       for cb in CuentaBancaria.objects.filter(activa=True).select_related("cuenta_contable")), CERO)
    k["caja"] = saldo_cuenta("1105", hasta=hoy, naturaleza="D")
    cxp = CuentaPorPagar.objects.filter(estado__in=["CAUSADA", "PARCIAL"])
    k["cxp"] = sum((c.saldo for c in cxp), CERO)
    k["cxp_vencidas"] = sum((c.saldo for c in cxp if c.vencimiento and c.vencimiento < hoy), CERO)
    k["ingresos_anio"] = saldo_cuenta("4", desde=hoy.replace(month=1, day=1), hasta=hoy, naturaleza="C")
    k["gastos_anio"] = sum((saldo_cuenta(c, desde=hoy.replace(month=1, day=1), hasta=hoy, naturaleza="D")
                            for c in "567"), CERO)
    k["resultado"] = k["ingresos_anio"] - k["gastos_anio"]
    # Presupuesto
    if ppto.activo():
        g = [f for f in ppto.ejecucion_gastos(hoy.year) if f["rubro"].acepta_movimiento]
        i = [f for f in ppto.ejecucion_ingresos(hoy.year) if f["rubro"].acepta_movimiento]
        dg = sum((f["definitiva"] for f in g), CERO)
        di = sum((f["definitiva"] for f in i), CERO)
        k["ppto_comprometido"] = _pct(sum((f["compromisos"] for f in g), CERO), dg)
        k["ppto_pagado"] = _pct(sum((f["pagos"] for f in g), CERO), dg)
        k["ppto_recaudado"] = _pct(sum((f["recaudado"] for f in i), CERO), di)
    # Almacén
    k["bajo_minimo"] = Material.objects.filter(activo=True, stock__lte=F("stock_minimo")).exclude(
        tipo_bien="SERVICIO").count()
    # Serie de 12 meses de facturación y recaudo
    serie = []
    for p in Periodo.objects.order_by("-anio", "-mes")[:12][::-1]:
        fs = Factura.objects.filter(periodo=p).exclude(estado="ANULADA")
        fac = fs.aggregate(t=Sum("total_mes"))["t"] or CERO
        serie.append({"p": str(p), "facturado": float(fac),
                      "recaudado": float(fac - (fs.aggregate(t=Sum("saldo"))["t"] or CERO))})
    import json
    return render(request, "reportes/gerencia.html", {"k": k, "serie": json.dumps(serie), "hoy": hoy})
