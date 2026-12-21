from django import forms

from core.forms import BaseForm, BaseModelForm
from lecturas.models import Periodo
from suscriptores.models import Ruta

from .models import CargoAdicional


class GenerarForm(BaseForm):
    periodo = forms.ModelChoiceField(queryset=Periodo.objects.exclude(estado=Periodo.CERRADO))
    ruta = forms.ModelChoiceField(queryset=Ruta.objects.all(), required=False,
                                  help_text="Opcional: facturar solo una ruta / ciclo.")


class AnularForm(BaseForm):
    motivo = forms.CharField(max_length=255, widget=forms.Textarea)


class CargoForm(BaseModelForm):
    class Meta:
        model = CargoAdicional
        fields = ["suscriptor", "concepto", "valor", "fecha"]
