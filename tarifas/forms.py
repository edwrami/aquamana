from django import forms

from core.forms import BaseForm, BaseModelForm

from .models import Tarifa


class TarifaForm(BaseModelForm):
    class Meta:
        model = Tarifa
        fields = "__all__"


class SimuladorForm(BaseForm):
    tarifa = forms.ModelChoiceField(queryset=Tarifa.objects.filter(activa=True))
    consumo = forms.IntegerField(label="Consumo (m³)", min_value=0, initial=20)
    acueducto = forms.BooleanField(required=False, initial=True)
    alcantarillado = forms.BooleanField(required=False, initial=True)
