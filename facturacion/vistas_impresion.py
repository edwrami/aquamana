import json

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from core.forms import BaseForm, BaseModelForm
from lecturas.models import Periodo
from suscriptores.models import Ruta

from . import impresion
from .models import Factura, FormatoImpresion


def _formato(pk=None):
    if pk:
        return get_object_or_404(FormatoImpresion, pk=pk)
    f = FormatoImpresion.objects.filter(predeterminado=True).first() or FormatoImpresion.objects.first()
    return f or FormatoImpresion.objects.create(nombre="Factura carta (ajustar al preimpreso)", predeterminado=True)


def _pdf(datos, nombre):
    r = HttpResponse(datos, content_type="application/pdf")
    r["Content-Disposition"] = f'inline; filename="{nombre}.pdf"'
    return r


class FormatoForm(BaseModelForm):
    disenio_texto = forms.CharField(label="Posición de cada campo (mm)", widget=forms.Textarea(attrs={"rows": 18,
                                    "style": "font-family:monospace;font-size:12px"}))

    class Meta:
        model = FormatoImpresion
        fields = ["nombre", "ancho_mm", "alto_mm", "desplazar_x", "desplazar_y", "solo_datos", "predeterminado"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["disenio_texto"].initial = json.dumps(self.instance.disenio, ensure_ascii=False, indent=1)

    def clean_disenio_texto(self):
        try:
            return json.loads(self.cleaned_data["disenio_texto"])
        except json.JSONDecodeError as e:
            raise forms.ValidationError(f"Formato inválido: {e}")


@login_required
@permission_required("facturacion.change_formatoimpresion", raise_exception=True)
def formato(request, pk=None):
    obj = get_object_or_404(FormatoImpresion, pk=pk) if pk else _formato()
    form = FormatoForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.disenio = form.cleaned_data["disenio_texto"]
        obj.save()
        if obj.predeterminado:
            FormatoImpresion.objects.exclude(pk=obj.pk).update(predeterminado=False)
        messages.success(request, "Formato guardado. Imprima la hoja de prueba para verificar.")
        return redirect("facturacion:formato", obj.pk)
    return render(request, "facturacion/formato.html", {"form": form, "f": obj,
                                                        "formatos": FormatoImpresion.objects.all(),
                                                        "ultima": Factura.objects.exclude(estado="ANULADA").first()})


@login_required
@permission_required("facturacion.view_factura", raise_exception=True)
def calibracion(request, pk):
    return _pdf(impresion.calibracion(_formato(pk)), "calibracion")


@login_required
@permission_required("facturacion.view_factura", raise_exception=True)
def una(request, pk):
    f = get_object_or_404(Factura, pk=pk)
    return _pdf(impresion.pdf([f], _formato(request.GET.get("formato"))), f"factura_{f.numero}")


class LoteForm(BaseForm):
    periodo = forms.ModelChoiceField(queryset=Periodo.objects.order_by("-anio", "-mes"))
    ruta = forms.ModelChoiceField(queryset=Ruta.objects.all(), required=False, help_text="Vacío = todas las rutas.")
    desde = forms.CharField(label="Desde el código", required=False)
    hasta = forms.CharField(label="Hasta el código", required=False)
    formato = forms.ModelChoiceField(queryset=FormatoImpresion.objects.all(), required=False)
    incluir_pagadas = forms.BooleanField(required=False, label="Incluir facturas ya pagadas")


@login_required
@permission_required("facturacion.view_factura", raise_exception=True)
def lote(request):
    form = LoteForm(request.GET or None)
    if request.GET and form.is_valid():
        d = form.cleaned_data
        qs = Factura.objects.filter(periodo=d["periodo"]).exclude(estado="ANULADA").select_related(
            "suscriptor__ruta", "suscriptor__barrio", "periodo", "lectura")
        if not d["incluir_pagadas"]:
            qs = qs.exclude(estado="PAGADA")
        if d["ruta"]:
            qs = qs.filter(suscriptor__ruta=d["ruta"])
        if d["desde"]:
            qs = qs.filter(suscriptor__codigo__gte=d["desde"])
        if d["hasta"]:
            qs = qs.filter(suscriptor__codigo__lte=d["hasta"])
        qs = qs.order_by("suscriptor__ruta__codigo", "suscriptor__orden_ruta", "suscriptor__codigo")
        if not qs.exists():
            messages.warning(request, "No hay facturas con esos filtros.")
        else:
            return _pdf(impresion.pdf(list(qs), d["formato"] or _formato()), f"facturas_{d['periodo']}")
    if FormatoImpresion.objects.count() == 0:
        _formato()
    return render(request, "core/formulario.html", {
        "form": form, "titulo": "Imprimir facturas en papel preimpreso",
        "ayuda": "Se genera un PDF con una factura por hoja, en el orden de la ruta. Ábralo, imprima en 'Tamaño real' "
                 "(100%, sin 'ajustar a la página') y alimente las hojas preimpresas en el mismo orden."})
