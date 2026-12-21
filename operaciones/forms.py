from django import forms

from core.forms import BaseForm, BaseModelForm
from suscriptores.models import Medidor

from .models import MovimientoInventario, OrdenTrabajo


class OrdenForm(BaseModelForm):
    class Meta:
        model = OrdenTrabajo
        fields = ["tipo", "prioridad", "suscriptor", "direccion", "descripcion", "pqr", "tecnico",
                  "fecha_programada", "valor_cobro", "estado", "latitud", "longitud"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["estado"].choices = [c for c in OrdenTrabajo.ESTADOS if c[0] != "EJECUTADA"]


class EjecutarForm(BaseForm):
    fecha_ejecucion = forms.DateTimeField(label="Fecha y hora de ejecución")
    informe = forms.CharField(label="Informe de ejecución", widget=forms.Textarea)
    valor_cobro = forms.DecimalField(label="Valor a cobrar al usuario", min_value=0, max_digits=12,
                                     decimal_places=2, required=False)
    medidor = forms.ModelChoiceField(queryset=Medidor.objects.filter(estado=Medidor.BODEGA), required=False,
                                     label="Medidor instalado (instalación/cambio)")
    lectura_inicial = forms.IntegerField(min_value=0, required=False, label="Lectura inicial del medidor")


class MaterialOrdenForm(BaseModelForm):
    class Meta:
        model = MovimientoInventario
        fields = ["material", "cantidad"]


class MovimientoForm(BaseModelForm):
    class Meta:
        model = MovimientoInventario
        fields = ["material", "tipo", "cantidad", "costo_unitario", "orden", "documento", "observacion", "fecha"]
