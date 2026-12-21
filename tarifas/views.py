from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import render

from core.models import Empresa

from .calculo import liquidar, rangos
from .forms import SimuladorForm


@login_required
@permission_required("tarifas.view_tarifa", raise_exception=True)
def simulador(request):
    form = SimuladorForm(request.GET or None)
    ctx = {"form": form}
    if form.is_bound and form.is_valid():
        empresa = Empresa.get()
        d = form.cleaned_data
        lineas = liquidar(d["tarifa"], d["consumo"], empresa, d["acueducto"], d["alcantarillado"])
        ctx.update(lineas=lineas, total=sum(l["valor"] for l in lineas), rangos=rangos(d["consumo"], empresa))
    return render(request, "tarifas/simulador.html", ctx)
