from django import forms
from django.forms import formset_factory

from contabilidad.models import Tercero
from core.forms import BaseForm, BaseModelForm, EstiloBootstrapMixin

from .models import CDP, LineaModificacion, Modificacion, Rubro


class LineaRubroForm(EstiloBootstrapMixin, forms.Form):
    rubro = forms.ModelChoiceField(queryset=Rubro.objects.none(), required=False)
    valor = forms.DecimalField(max_digits=18, decimal_places=2, min_value=0, required=False)

    def __init__(self, *a, rubros=None, **k):
        super().__init__(*a, **k)
        if rubros is not None:
            self.fields["rubro"].queryset = rubros


LineasFormSet = formset_factory(LineaRubroForm, extra=5)


class CDPForm(BaseForm):
    fecha = forms.DateField()
    dependencia = forms.CharField(label="Dependencia solicitante", required=False)
    solicitante = forms.CharField(required=False)
    objeto = forms.CharField(widget=forms.Textarea)


class RPForm(BaseForm):
    fecha = forms.DateField()
    tercero = forms.ModelChoiceField(queryset=Tercero.objects.filter(activo=True))
    contrato = forms.CharField(label="Contrato / orden / acto", required=False)
    objeto = forms.CharField(widget=forms.Textarea)


class ModificacionForm(BaseModelForm):
    class Meta:
        model = Modificacion
        fields = ["anio", "fecha", "tipo", "acto_administrativo", "descripcion"]


class LineaModificacionForm(BaseModelForm):
    class Meta:
        model = LineaModificacion
        fields = ["rubro", "credito", "contracredito"]

    def __init__(self, *a, anio=None, **k):
        super().__init__(*a, **k)
        self.fields["rubro"].queryset = Rubro.objects.filter(anio=anio, acepta_movimiento=True)


class ImportarRubrosForm(BaseForm):
    anio = forms.IntegerField(label="Vigencia", min_value=2000, max_value=2100)
    archivo = forms.FileField(help_text="CSV: código;nombre;tipo (INGRESO/GASTO);apropiación;detalle (S/N);fuente")


class ConsolidarForm(BaseForm):
    anio = forms.IntegerField(label="Año", min_value=2000, max_value=2100)
    mes = forms.IntegerField(min_value=1, max_value=12)
