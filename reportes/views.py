import csv
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from facturacion.models import Factura
from lecturas.models import Lectura, Periodo
from operaciones.models import Material, OrdenTrabajo
from pqr.models import PQR
from recaudo.models import Pago
from suscriptores.models import Suscriptor

CERO = Decimal("0")


@login_required
def dashboard(request):
    hoy = timezone.localdate()
    periodo = Periodo.objects.exclude(facturas=None).order_by("-anio", "-mes").first()
    facturado = recaudo_periodo = CERO
    if periodo:
        facturado = periodo.facturas.exclude(estado="ANULADA").aggregate(t=Sum("total_mes"))["t"] or CERO
        recaudo_periodo = facturado - (periodo.facturas.exclude(estado__in=["ANULADA", "FINANCIADA"])
                                       .aggregate(t=Sum("saldo"))["t"] or CERO)
    cartera = Factura.objects.filter(estado__in=["PENDIENTE", "PARCIAL"]).aggregate(t=Sum("saldo"))["t"] or CERO
    vencida = (Factura.objects.filter(estado__in=["PENDIENTE", "PARCIAL"], fecha_vencimiento__lt=hoy)
               .aggregate(t=Sum("saldo"))["t"] or CERO)

    # Últimos 6 periodos: facturado vs recaudado
    serie = []
    for p in reversed(list(Periodo.objects.exclude(facturas=None).order_by("-anio", "-mes")[:6])):
        fs = p.facturas.exclude(estado="ANULADA")
        total = fs.aggregate(t=Sum("total_mes"))["t"] or CERO
        pend = fs.exclude(estado="FINANCIADA").aggregate(t=Sum("saldo"))["t"] or CERO
        m3 = fs.aggregate(t=Sum("consumo_m3"))["t"] or 0
        serie.append({"periodo": str(p), "facturado": float(total), "recaudado": float(total - pend), "m3": m3})

    estados = dict(Suscriptor.objects.values_list("estado").annotate(n=Count("id")))
    ctx = {
        "periodo": periodo,
        "kpi": {
            "activos": estados.get("ACTIVO", 0), "suspendidos": estados.get("SUSPENDIDO", 0) + estados.get("CORTADO", 0),
            "facturado": facturado, "recaudo_periodo": recaudo_periodo,
            "eficiencia": round(recaudo_periodo * 100 / facturado, 1) if facturado else 0,
            "cartera": cartera, "vencida": vencida,
            "recaudo_hoy": Pago.objects.filter(fecha=hoy, estado="APLICADO").aggregate(t=Sum("valor"))["t"] or CERO,
            "pqr_abiertas": PQR.objects.filter(estado__in=["RADICADA", "EN_TRAMITE"]).count(),
            "pqr_vencidas": PQR.objects.filter(estado__in=["RADICADA", "EN_TRAMITE"], fecha_vencimiento__lt=hoy).count(),
            "ot_abiertas": OrdenTrabajo.objects.filter(estado__in=OrdenTrabajo.ABIERTAS).count(),
            "criticas": Lectura.objects.filter(requiere_critica=True, critica_revisada=False).count(),
        },
        "serie": serie,
        "pqr_proximas": PQR.objects.filter(estado__in=["RADICADA", "EN_TRAMITE"]).order_by("fecha_vencimiento")[:6],
        "ot_urgentes": (OrdenTrabajo.objects.filter(estado__in=OrdenTrabajo.ABIERTAS)
                        .select_related("suscriptor").order_by("-prioridad", "fecha_creacion")[:6]),
        "materiales_bajos": [m for m in Material.objects.all() if m.bajo_minimo][:6],
    }
    from core import diagnostico, guias
    ctx["revision"] = diagnostico.revisar(request.user)[:12]  # lo que SIAA encontró por corregir, lo más grave primero
    ctx["mis_roles"] = [(n, guias.ROLES[n]) for n in request.user.groups.values_list("name", flat=True) if n in guias.ROLES]
    return render(request, "reportes/dashboard.html", ctx)


@login_required
def consumos(request):
    periodos = Periodo.objects.exclude(lecturas=None).order_by("-anio", "-mes")
    pid = request.GET.get("periodo") or (periodos.first().pk if periodos.exists() else None)
    filas = []
    if pid:
        filas = (Lectura.objects.filter(periodo_id=pid)
                 .values("suscriptor__uso", "suscriptor__estrato")
                 .annotate(n=Count("id"), m3=Sum("consumo_facturado"), prom=Avg("consumo_facturado"))
                 .order_by("suscriptor__uso", "suscriptor__estrato"))
    return render(request, "reportes/consumos.html", {
        "periodos": periodos, "pid": int(pid) if pid else None, "filas": filas,
        "total_m3": sum(f["m3"] or 0 for f in filas), "total_n": sum(f["n"] for f in filas)})


@login_required
def recaudo(request):
    hoy = timezone.localdate()
    desde = request.GET.get("desde") or hoy.replace(day=1).isoformat()
    hasta = request.GET.get("hasta") or hoy.isoformat()
    pagos = Pago.objects.filter(estado="APLICADO", fecha__range=(desde, hasta))
    if request.GET.get("csv"):
        resp = HttpResponse(content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="recaudo.csv"'
        resp.write("﻿")
        w = csv.writer(resp, delimiter=";")
        w.writerow(["Recibo", "Fecha", "Código", "Suscriptor", "Valor", "Medio", "Punto", "Referencia"])
        for p in pagos.select_related("suscriptor", "punto"):
            w.writerow([p.numero, p.fecha, p.suscriptor.codigo, p.suscriptor.nombre, p.valor,
                        p.get_medio_display(), p.punto, p.referencia])
        return resp
    return render(request, "reportes/recaudo.html", {
        "desde": desde, "hasta": hasta,
        "por_punto": pagos.values("punto__nombre").annotate(n=Count("id"), t=Sum("valor")).order_by("-t"),
        "por_medio": pagos.values("medio").annotate(n=Count("id"), t=Sum("valor")).order_by("-t"),
        "por_mes": pagos.annotate(m=TruncMonth("fecha")).values("m").annotate(n=Count("id"), t=Sum("valor")).order_by("m"),
        "total": pagos.aggregate(t=Sum("valor"), n=Count("id")), "medios": dict(Pago.MEDIOS)})


@login_required
def facturacion(request):
    filas = []
    for p in Periodo.objects.exclude(facturas=None).order_by("-anio", "-mes")[:24]:
        fs = p.facturas.exclude(estado="ANULADA")
        a = fs.aggregate(n=Count("id"), t=Sum("total_mes"), m3=Sum("consumo_m3"))
        pend = fs.exclude(estado="FINANCIADA").aggregate(s=Sum("saldo"))["s"] or CERO
        t = a["t"] or CERO
        filas.append({"p": p, "n": a["n"], "t": t, "m3": a["m3"] or 0, "pend": pend, "rec": t - pend,
                      "ef": round((t - pend) * 100 / t, 1) if t else 0})
    return render(request, "reportes/facturacion.html", {"filas": filas})


@login_required
def indicadores(request):
    """Indicadores de gestión: PQR, órdenes y micromedición."""
    total_s = Suscriptor.objects.exclude(estado="RETIRADO").count()
    con_medidor = Suscriptor.objects.exclude(estado="RETIRADO").filter(medidores__estado="INSTALADO").distinct().count()
    pqr_resp = PQR.objects.filter(fecha_respuesta__isnull=False)
    a_tiempo = sum(1 for p in pqr_resp if timezone.localtime(p.fecha_respuesta).date() <= p.fecha_vencimiento)
    return render(request, "reportes/indicadores.html", {
        "micromedicion": round(con_medidor * 100 / total_s, 1) if total_s else 0,
        "con_medidor": con_medidor, "total_s": total_s,
        "pqr_por_causal": PQR.objects.values("causal").annotate(n=Count("id")).order_by("-n"),
        "causales": dict(PQR.CAUSALES),
        "pqr_oportunidad": round(a_tiempo * 100 / pqr_resp.count(), 1) if pqr_resp.count() else 0,
        "ot_por_tipo": OrdenTrabajo.objects.values("tipo", "estado").annotate(n=Count("id")).order_by("tipo"),
        "tipos_ot": dict(OrdenTrabajo.TIPOS), "estados_ot": dict(OrdenTrabajo.ESTADOS),
        "por_estado": Suscriptor.objects.values("estado").annotate(n=Count("id")),
    })
