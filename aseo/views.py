from decimal import Decimal

from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count, Sum
from django.shortcuts import render

from facturacion.models import DetalleFactura
from lecturas.models import Periodo

TIPOS_ASEO = ["CF_ASE", "VAR_ASE", "APR_ASE", "ASEO_TERCERO"]


@login_required
@permission_required("aseo.view_tarifaaseo", raise_exception=True)
def informe(request):
    periodos = Periodo.objects.order_by("-anio", "-mes")[:36]
    pid = request.GET.get("periodo") or (periodos[0].pk if periodos else None)
    periodo = Periodo.objects.filter(pk=pid).first() if pid else None
    filas, total, toneladas = [], Decimal("0"), Decimal("0")
    tercero = {}
    if periodo:
        qs = (DetalleFactura.objects.filter(factura__periodo=periodo, tipo__in=TIPOS_ASEO)
              .exclude(factura__estado="ANULADA"))
        filas = list(qs.values("tipo", "factura__suscriptor__uso", "factura__suscriptor__estrato")
                     .annotate(n=Count("factura", distinct=True), valor=Sum("valor"), cant=Sum("cantidad"))
                     .order_by("factura__suscriptor__uso", "factura__suscriptor__estrato", "tipo"))
        total = sum((f["valor"] for f in filas), Decimal("0"))
        toneladas = qs.filter(tipo__in=["VAR_ASE", "ASEO_TERCERO"], concepto__icontains="recolección") \
            .aggregate(t=Sum("cantidad"))["t"] or Decimal("0")
        sub = qs.filter(tipo="ASEO_TERCERO").aggregate(t=Sum("valor"))["t"] or Decimal("0")
        if sub:
            from .models import PrestadorAseo
            p = PrestadorAseo.objects.filter(propio=False, activo=True).first()
            comision = (sub * (p.comision_pct if p else 0) / 100).quantize(Decimal("1"))
            tercero = {"prestador": p, "facturado": sub, "comision": comision, "neto": sub - comision}
    return render(request, "aseo/informe.html", {"periodos": periodos, "periodo": periodo, "filas": filas,
                                                 "total": total, "toneladas": toneladas, "tercero": tercero})
