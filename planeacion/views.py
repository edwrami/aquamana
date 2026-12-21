from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, render

from .models import Plan


@login_required
@permission_required("planeacion.view_plan", raise_exception=True)
def seguimiento(request, pk):
    plan = get_object_or_404(Plan, pk=pk)
    componentes = plan.componentes.prefetch_related("metas__avances", "metas__proyectos").order_by("codigo")
    return render(request, "planeacion/seguimiento.html", {"plan": plan, "componentes": componentes})
