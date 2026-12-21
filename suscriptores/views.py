from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, render

from lecturas.models import Periodo

from .models import Suscriptor


@login_required
@permission_required("suscriptores.view_suscriptor", raise_exception=True)
def detalle(request, pk):
    s = get_object_or_404(Suscriptor.objects.select_related("barrio", "ruta"), pk=pk)
    lecturas = s.lecturas.select_related("periodo").order_by("-periodo__anio", "-periodo__mes")[:12]
    ctx = {
        "s": s,
        "medidores": s.medidores.all(),
        "lecturas": lecturas,
        "historico": list(reversed([(str(l.periodo), l.consumo_facturado) for l in lecturas])),
        "facturas": s.facturas.select_related("periodo").order_by("-periodo__anio", "-periodo__mes")[:12],
        "pagos": s.pagos.order_by("-fecha")[:10],
        "pqrs": s.pqrs.order_by("-fecha_radicacion")[:10],
        "ordenes": s.ordenes.order_by("-fecha_creacion")[:10],
        "acuerdos": s.acuerdos.order_by("-fecha"),
        "cargos": s.cargos_adicionales.filter(factura__isnull=True),
        "periodos": Periodo.objects.exclude(estado=Periodo.CERRADO).order_by("-anio", "-mes")[:4],
    }
    return render(request, "suscriptores/detalle.html", ctx)
