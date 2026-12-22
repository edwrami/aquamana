import csv

from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.forms import BaseModelForm

from .models import Acta, Contrato, Garantia


class ActaForm(BaseModelForm):
    class Meta:
        model = Acta
        fields = ["tipo", "fecha", "valor", "dias", "descripcion", "archivo"]


class GarantiaForm(BaseModelForm):
    class Meta:
        model = Garantia
        exclude = ["contrato"]


@login_required
@permission_required("contratacion.view_contrato", raise_exception=True)
def contrato(request, pk):
    c = get_object_or_404(Contrato.objects.select_related("contratista", "registro_presupuestal", "cdp"), pk=pk)
    accion = request.POST.get("accion")
    fa = ActaForm(request.POST if accion == "acta" else None, request.FILES if accion == "acta" else None)
    fg = GarantiaForm(request.POST if accion == "garantia" else None)
    if request.method == "POST" and request.user.has_perm("contratacion.change_contrato"):
        form = fa if request.POST.get("accion") == "acta" else fg
        if form.is_valid():
            o = form.save(commit=False)
            o.contrato = c
            o.save()
            return redirect("contratacion:contrato", c.pk)
    hoy = timezone.localdate()
    return render(request, "contratacion/contrato.html", {"c": c, "actas": c.actas.all(), "garantias": c.garantias.all(),
                                                          "fa": fa, "fg": fg, "hoy": hoy})


@login_required
@permission_required("contratacion.view_contrato", raise_exception=True)
def exportar(request):
    """Relación de contratos para SIA Observa / SIRECI (ajuste columnas al formato vigente del ente de control)."""
    anio = int(request.GET.get("anio") or timezone.localdate().year)
    r = HttpResponse(content_type="text/csv; charset=utf-8")
    r["Content-Disposition"] = f'attachment; filename="contratos_{anio}.csv"'
    r.write("\ufeff")
    w = csv.writer(r, delimiter=";")
    w.writerow(["Número", "Modalidad", "Tipo", "Objeto", "Tipo doc. contratista", "Documento", "DV", "Contratista",
                "Valor inicial", "Adiciones", "Valor total", "Plazo días", "Fecha firma", "Fecha inicio",
                "Fecha terminación", "CDP", "RP", "Rubros", "Supervisor", "Proceso SECOP", "Estado", "Pagado"])
    for c in Contrato.objects.filter(anio=anio).select_related("contratista", "cdp", "registro_presupuestal", "supervisor"):
        rubros = ", ".join(l.rubro.codigo for l in c.registro_presupuestal.lineas.select_related("rubro")) \
            if c.registro_presupuestal_id else ""
        t = c.contratista
        w.writerow([c.numero, c.get_modalidad_display(), c.get_tipo_display(), c.objeto, t.tipo_documento, t.documento,
                    t.dv, t.nombre, c.valor, c.adiciones, c.valor_total, c.plazo_dias, c.fecha_firma or "",
                    c.fecha_inicio or "", c.fecha_terminacion or "", c.cdp.numero if c.cdp_id else "",
                    c.registro_presupuestal.numero if c.registro_presupuestal_id else "", rubros,
                    c.supervisor.get_full_name() if c.supervisor_id else "", c.numero_proceso, c.get_estado_display(),
                    c.pagado])
    return r
