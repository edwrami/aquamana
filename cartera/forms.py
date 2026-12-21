from decimal import Decimal

from django import forms

from core.forms import BaseForm
from recaudo.models import Pago, PuntoRecaudo


class AcuerdoForm(BaseForm):
    cuota_inicial = forms.DecimalField(min_value=0, max_digits=14, decimal_places=2, initial=0)
    numero_cuotas = forms.IntegerField(min_value=1, max_value=60, initial=6)
    tasa_interes = forms.DecimalField(label="Interés mensual (%)", min_value=0, max_value=5, decimal_places=2,
                                      initial=Decimal("1.0"))
    punto = forms.ModelChoiceField(queryset=PuntoRecaudo.objects.filter(activo=True), required=False,
                                   label="Punto de recaudo (cuota inicial)")
    medio = forms.ChoiceField(choices=Pago.MEDIOS, label="Medio de pago (cuota inicial)")
    observaciones = forms.CharField(widget=forms.Textarea, required=False)
