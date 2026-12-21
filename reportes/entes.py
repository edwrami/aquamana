"""Informes para entes de control y DIAN (exportación CSV). Las estructuras oficiales cambian: verifique cada año el
instructivo vigente de la CGN (CHIP), la Contraloría (SIA / SIRECI), MinHacienda (CUIPO), Superservicios (SUI) y la
DIAN (exógena, formulario 350) y ajuste las columnas si es necesario."""
import calendar
import csv
import datetime
from collections import defaultdict
from decimal import Decimal

from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

CERO = Decimal("0")

INFORMES = [
    ("chip", "CHIP CGN — Saldos y movimientos (trimestral)", "trimestre"),
    ("cuipo_ingresos", "CUIPO — Ejecución presupuestal de ingresos", "trimestre"),
    ("cuipo_gastos", "CUIPO — Ejecución presupuestal de gastos", "trimestre"),
    ("sia_f03", "SIA Contraloría F03 — Cuentas bancarias", "mes"),
    ("sui_comercial", "SUI Superservicios — Facturación comercial por suscriptor", "mes"),
    ("exogena_1001", "Exógena DIAN formato 1001 — Pagos y retenciones por tercero", "anio"),
    ("f350", "Formulario 350 — Resumen de retenciones del mes", "mes"),
    ("reteica", "ReteICA — Retenciones de industria y comercio practicadas", "mes"),
]
CONCEPTO_1001 = {"NOMINA": "5001", "HONORARIOS": "5002", "SERVICIO": "5004", "ARRENDAMIENTO": "5005",
                 "COMPRA": "5007", "OBRA": "5004", "SERVICIOS_PUBLICOS": "5004", "IMPUESTO": "5016", "OTRO": "5016"}


def _csv(nombre, cabecera, filas):
    r = HttpResponse(content_type="text/csv; charset=utf-8")
    r["Content-Disposition"] = f'attachment; filename="{nombre}.csv"'
    r.write("\ufeff")
    w = csv.writer(r, delimiter=";")
    w.writerow(cabecera)
    for f in filas:
        w.writerow(f)
    return r


def _rango(tipo, anio, valor):
    if tipo == "trimestre":
        m = int(valor) * 3
        return datetime.date(anio, m - 2, 1), datetime.date(anio, m, calendar.monthrange(anio, m)[1])
    if tipo == "mes":
        m = int(valor)
        return datetime.date(anio, m, 1), datetime.date(anio, m, calendar.monthrange(anio, m)[1])
    return datetime.date(anio, 1, 1), datetime.date(anio, 12, 31)


@login_required
@permission_required("contabilidad.view_comprobante", raise_exception=True)
def entes(request):
    hoy = timezone.localdate()
    codigo = request.GET.get("informe")
    if codigo:
        anio = int(request.GET.get("anio") or hoy.year)
        tipo = dict((c, t) for c, _, t in INFORMES)[codigo]
        desde, hasta = _rango(tipo, anio, request.GET.get("periodo") or 1)
        return globals()[f"_{codigo}"](desde, hasta)
    return render(request, "reportes/entes.html", {"informes": INFORMES, "hoy": hoy})


def _chip(desde, hasta):
    from contabilidad.models import CuentaContable
    from contabilidad.services import saldos
    nombres = dict(CuentaContable.objects.values_list("codigo", "nombre"))
    previo = saldos(hasta=desde - datetime.timedelta(days=1))
    mov = saldos(desde=desde, hasta=hasta)
    filas = defaultdict(lambda: [CERO] * 3)
    for cod, (d, c) in previo.items():
        filas[cod[:6]][0] += d - c
    for cod, (d, c) in mov.items():
        filas[cod[:6]][1] += d
        filas[cod[:6]][2] += c
    salida = []
    for cod in sorted(filas):
        ini, d, c = filas[cod]
        nat_d = cod[:1] in "15679"
        s_ini, s_fin = (ini, ini + d - c) if nat_d else (-ini, -(ini + d - c))
        salida.append([cod, nombres.get(cod, ""), s_ini, d, c, s_fin, s_fin, 0])
    return _csv(f"chip_saldos_{desde:%Y%m}_{hasta:%Y%m}", ["Código", "Nombre", "Saldo inicial", "Movimiento débito",
                                                           "Movimiento crédito", "Saldo final", "Saldo final corriente",
                                                           "Saldo final no corriente"], salida)


def _cuipo_ingresos(desde, hasta):
    from presupuesto.services import ejecucion_ingresos
    filas = [[f["rubro"].codigo, f["rubro"].nombre, f["rubro"].fuente, f["apropiacion_inicial"], f["definitiva"],
              f["reconocido"], f["recaudado"]] for f in ejecucion_ingresos(hasta.year)]
    return _csv(f"cuipo_ingresos_{hasta:%Y%m}", ["Código rubro (CCPET)", "Nombre", "Fuente", "Presupuesto inicial",
                                                 "Presupuesto definitivo", "Reconocimiento", "Recaudo acumulado"], filas)


def _cuipo_gastos(desde, hasta):
    from presupuesto.services import ejecucion_gastos
    filas = [[f["rubro"].codigo, f["rubro"].nombre, f["rubro"].fuente, f["apropiacion_inicial"], f["definitiva"],
              f["disponibilidades"], f["compromisos"], f["obligaciones"], f["pagos"]] for f in ejecucion_gastos(hasta.year)]
    return _csv(f"cuipo_gastos_{hasta:%Y%m}", ["Código rubro (CCPET)", "Nombre", "Fuente", "Apropiación inicial",
                                               "Apropiación definitiva", "CDP", "Compromisos", "Obligaciones", "Pagos"],
                filas)


def _sia_f03(desde, hasta):
    from contabilidad.services import saldo_cuenta
    from tesoreria.models import Conciliacion, CuentaBancaria
    filas = []
    for cb in CuentaBancaria.objects.select_related("cuenta_contable"):
        c = Conciliacion.objects.filter(cuenta_bancaria=cb, anio=hasta.year, mes=hasta.month).first()
        filas.append([cb.banco, cb.numero, cb.get_tipo_display(), cb.nombre, cb.cuenta_contable.codigo,
                      saldo_cuenta(cb.cuenta_contable.codigo, hasta=hasta, naturaleza="D"),
                      c.saldo_extracto if c else ""])
    return _csv(f"sia_f03_bancos_{hasta:%Y%m}", ["Banco", "Número de cuenta", "Tipo", "Destinación",
                                                 "Cuenta contable", "Saldo en libros", "Saldo en extracto"], filas)


def _sui_comercial(desde, hasta):
    from facturacion.models import DetalleFactura, Factura
    filas = []
    facts = (Factura.objects.filter(fecha_emision__range=(desde, hasta)).exclude(estado="ANULADA")
             .select_related("suscriptor", "periodo"))
    for f in facts:
        det = defaultdict(lambda: CERO)
        for d in f.detalles.all():
            det[d.tipo] += d.valor
        acu = sum((det[t] for t in ("CF_ACU", "BAS_ACU", "COM_ACU", "SUN_ACU")), CERO)
        alc = sum((det[t] for t in ("CF_ALC", "BAS_ALC", "COM_ALC", "SUN_ALC")), CERO)
        ase = sum((det[t] for t in ("CF_ASE", "VAR_ASE", "APR_ASE", "ASEO_TERCERO")), CERO)
        s = f.suscriptor
        filas.append([s.codigo, f.numero, str(f.periodo), s.get_uso_display(), s.estrato or "", f.consumo_m3,
                      f.tipo_consumo, det["CF_ACU"], acu, det["CF_ALC"], alc, ase, det["SUBSIDIO"],
                      det["CONTRIBUCION"], f.total_mes, f.fecha_emision, f.fecha_vencimiento])
    return _csv(f"sui_comercial_{hasta:%Y%m}", ["NIU / código", "Factura", "Periodo", "Uso", "Estrato",
                                                "Consumo m3", "Tipo de consumo", "Cargo fijo acueducto",
                                                "Total acueducto", "Cargo fijo alcantarillado", "Total alcantarillado",
                                                "Total aseo", "Subsidio", "Contribución", "Total del mes", "Expedición",
                                                "Vencimiento"], filas)


def _exogena_1001(desde, hasta):
    from tesoreria.models import CuentaPorPagar, RetencionPracticada
    agg = defaultdict(lambda: [CERO, CERO, CERO, CERO])
    for c in CuentaPorPagar.objects.filter(fecha__range=(desde, hasta)).exclude(estado="ANULADA").select_related("tercero"):
        k = (CONCEPTO_1001.get(c.tipo, "5016"), c.tercero_id)
        agg[k][0] += c.subtotal
        agg[k][1] += c.iva
    for r in RetencionPracticada.objects.filter(cuenta_por_pagar__fecha__range=(desde, hasta)).exclude(
            cuenta_por_pagar__estado="ANULADA").select_related("concepto", "cuenta_por_pagar"):
        k = (CONCEPTO_1001.get(r.cuenta_por_pagar.tipo, "5016"), r.cuenta_por_pagar.tercero_id)
        if r.concepto.impuesto == "RENTA":
            agg[k][2] += r.valor
        elif r.concepto.impuesto == "IVA":
            agg[k][3] += r.valor
    from contabilidad.models import Tercero
    ters = Tercero.objects.in_bulk({t for _, t in agg})
    filas = []
    for (concepto, tid), (pago, iva, ret, reteiva) in sorted(agg.items()):
        t = ters[tid]
        apellidos_nombre = t.nombre if t.tipo_persona == "NATURAL" else ""
        filas.append([concepto, t.tipo_documento, t.documento, t.dv, apellidos_nombre,
                      t.nombre if t.tipo_persona == "JURIDICA" else "", t.direccion, t.municipio, pago, 0, iva, 0, ret,
                      0, reteiva, 0])
    return _csv(f"exogena_1001_{hasta.year}", ["Concepto", "Tipo documento", "Número identificación", "DV",
                                               "Apellidos y nombres", "Razón social", "Dirección", "Municipio",
                                               "Pago o abono deducible", "Pago no deducible", "IVA deducible",
                                               "IVA no deducible", "Retención renta practicada", "Retención asumida",
                                               "ReteIVA régimen común", "ReteIVA no domiciliados"], filas)


def _retenciones(desde, hasta, impuestos):
    from nomina.models import LineaLiquidacion
    from tesoreria.models import RetencionPracticada
    filas = list(RetencionPracticada.objects.filter(cuenta_por_pagar__fecha__range=(desde, hasta),
                                                    concepto__impuesto__in=impuestos)
                 .exclude(cuenta_por_pagar__estado="ANULADA")
                 .values("concepto__impuesto", "concepto__codigo", "concepto__nombre")
                 .annotate(base=Sum("base"), valor=Sum("valor")).order_by("concepto__impuesto", "concepto__codigo"))
    salida = [[f["concepto__impuesto"], f["concepto__codigo"], f["concepto__nombre"], f["base"], f["valor"]]
              for f in filas]
    if "RENTA" in impuestos:
        n = LineaLiquidacion.objects.filter(concepto__codigo="RETEFUENTE",
                                            liquidacion__periodo__fecha_pago__range=(desde, hasta))
        t = n.aggregate(b=Sum("base"), v=Sum("valor"))
        if t["v"]:
            salida.append(["RENTA", "NOMINA", "Rentas de trabajo (nómina)", t["b"], t["v"]])
    return salida


def _f350(desde, hasta):
    return _csv(f"f350_{hasta:%Y%m}", ["Impuesto", "Código", "Concepto", "Base", "Retención"],
                _retenciones(desde, hasta, ["RENTA", "IVA"]))


def _reteica(desde, hasta):
    return _csv(f"reteica_{hasta:%Y%m}", ["Impuesto", "Código", "Concepto", "Base", "Retención"],
                _retenciones(desde, hasta, ["ICA"]))
