from decimal import Decimal

from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from .models import Comprobante, CuentaContable, Movimiento


def _rango(request):
    hoy = timezone.localdate()
    desde = request.GET.get("desde") or hoy.replace(month=1, day=1).isoformat()
    hasta = request.GET.get("hasta") or hoy.isoformat()
    return desde, hasta


@login_required
@permission_required("contabilidad.view_comprobante", raise_exception=True)
def comprobante(request, pk):
    c = get_object_or_404(Comprobante, pk=pk)
    return render(request, "contabilidad/comprobante.html",
                  {"c": c, "movs": c.movimientos.select_related("cuenta").order_by("-debito", "cuenta__codigo")})


@login_required
@permission_required("contabilidad.view_comprobante", raise_exception=True)
def balance(request):
    desde, hasta = _rango(request)
    filas = []
    td = tc = Decimal("0")
    datos = (Movimiento.objects.filter(comprobante__fecha__range=(desde, hasta))
             .values("cuenta__codigo", "cuenta__nombre", "cuenta__naturaleza", "cuenta_id")
             .annotate(d=Sum("debito"), c=Sum("credito")).order_by("cuenta__codigo"))
    for f in datos:
        saldo = f["d"] - f["c"] if f["cuenta__naturaleza"] == "D" else f["c"] - f["d"]
        filas.append({**f, "saldo": saldo})
        td += f["d"]
        tc += f["c"]
    return render(request, "contabilidad/balance.html",
                  {"filas": filas, "td": td, "tc": tc, "desde": desde, "hasta": hasta})


@login_required
@permission_required("contabilidad.view_comprobante", raise_exception=True)
def auxiliar(request, pk):
    cta = get_object_or_404(CuentaContable, pk=pk)
    desde, hasta = _rango(request)
    previos = Movimiento.objects.filter(cuenta=cta, comprobante__fecha__lt=desde).aggregate(
        d=Sum("debito"), c=Sum("credito"))
    signo = 1 if cta.naturaleza == "D" else -1
    saldo = signo * ((previos["d"] or 0) - (previos["c"] or 0))
    inicial = saldo
    filas = []
    for m in (Movimiento.objects.filter(cuenta=cta, comprobante__fecha__range=(desde, hasta))
              .select_related("comprobante").order_by("comprobante__fecha", "id")):
        saldo += signo * (m.debito - m.credito)
        filas.append((m, saldo))
    return render(request, "contabilidad/auxiliar.html",
                  {"cta": cta, "filas": filas, "inicial": inicial, "desde": desde, "hasta": hasta})
