from django import forms

from core.forms import BaseForm, BaseModelForm
from suscriptores.models import Ruta, Suscriptor

from .models import Lectura, Periodo


class PeriodoForm(BaseModelForm):
    class Meta:
        model = Periodo
        fields = "__all__"


class LecturaForm(BaseModelForm):
    class Meta:
        model = Lectura
        fields = ["periodo", "suscriptor", "lectura_anterior", "lectura_actual", "novedad", "observacion",
                  "foto", "latitud", "longitud", "fecha_lectura"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["periodo"].queryset = Periodo.objects.filter(estado=Periodo.ABIERTO)
        self.fields["suscriptor"].queryset = Suscriptor.objects.filter(
            estado__in=Suscriptor.ESTADOS_FACTURABLES)


class CriticaForm(BaseModelForm):
    class Meta:
        model = Lectura
        fields = ["lectura_actual", "novedad", "observacion"]


class DigitarForm(BaseForm):
    periodo = forms.ModelChoiceField(queryset=Periodo.objects.filter(estado=Periodo.ABIERTO))
    ruta = forms.ModelChoiceField(queryset=Ruta.objects.all())
