from django import forms

from core.forms import BaseForm

from .models import Pago, PuntoRecaudo


class PagoForm(BaseForm):
    buscar = forms.CharField(label="Código de suscriptor o número de factura", max_length=40)
    valor = forms.DecimalField(min_value=1, max_digits=14, decimal_places=2)
    fecha = forms.DateField()
    medio = forms.ChoiceField(choices=Pago.MEDIOS, label="Medio de pago")
    punto = forms.ModelChoiceField(queryset=PuntoRecaudo.objects.filter(activo=True), label="Punto de recaudo")
    referencia = forms.CharField(max_length=60, required=False)
    observacion = forms.CharField(max_length=255, required=False)

    def clean_buscar(self):
        from facturacion.models import Factura
        from suscriptores.models import Suscriptor
        texto = self.cleaned_data["buscar"].strip()
        factura = Factura.objects.filter(numero__iexact=texto).select_related("suscriptor").first()
        if factura:
            self.suscriptor, self.factura = factura.suscriptor, factura
            return texto
        s = Suscriptor.objects.filter(codigo=texto).first()
        if not s:
            raise forms.ValidationError("No se encontró suscriptor ni factura con ese dato.")
        self.suscriptor, self.factura = s, None
        return texto


class AnularPagoForm(BaseForm):
    motivo = forms.CharField(max_length=200, widget=forms.Textarea)
