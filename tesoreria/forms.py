from django import forms

from contabilidad.models import CuentaContable, Tercero
from core.forms import BaseForm, BaseModelForm

from .models import Conciliacion, CuentaBancaria, CuentaPorPagar, Egreso, ReciboCaja


class CuentaPorPagarForm(BaseModelForm):
    class Meta:
        model = CuentaPorPagar
        fields = ["tipo", "tercero", "fecha", "vencimiento", "documento_soporte", "descripcion", "cuenta_debito",
                  "subtotal", "iva", "iva_descontable", "conceptos_retencion", "registro_presupuestal", "rubro"]
        widgets = {"conceptos_retencion": forms.CheckboxSelectMultiple}

    def __init__(self, *a, presupuesto=False, **k):
        super().__init__(*a, **k)
        self.fields["conceptos_retencion"].queryset = self.fields["conceptos_retencion"].queryset.filter(activo=True)
        self.fields["conceptos_retencion"].widget.attrs["class"] = "list-unstyled small"
        self.fields["cuenta_debito"].queryset = CuentaContable.objects.filter(activa=True, acepta_movimiento=True)
        self.fields["tercero"].queryset = Tercero.objects.filter(activo=True)
        if presupuesto:
            self.fields["registro_presupuestal"].required = True
            self.fields["registro_presupuestal"].queryset = self.fields["registro_presupuestal"].queryset.filter(
                estado="VIGENTE")
            self.fields["rubro"].help_text = "Solo si el RP afecta varios rubros."
        else:
            del self.fields["registro_presupuestal"]
            del self.fields["rubro"]


class EgresoForm(BaseModelForm):
    class Meta:
        model = Egreso
        fields = ["fecha", "cuenta_bancaria", "medio", "numero_cheque", "concepto"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["cuenta_bancaria"].queryset = CuentaBancaria.objects.filter(activa=True)


class ReciboCajaForm(BaseModelForm):
    class Meta:
        model = ReciboCaja
        fields = ["fecha", "tercero", "cuenta_bancaria", "cuenta_credito", "rubro", "concepto", "valor"]

    def __init__(self, *a, presupuesto=False, **k):
        super().__init__(*a, **k)
        self.fields["cuenta_credito"].queryset = CuentaContable.objects.filter(activa=True, acepta_movimiento=True)
        self.fields["cuenta_bancaria"].queryset = CuentaBancaria.objects.filter(activa=True)
        if presupuesto:
            self.fields["rubro"].queryset = self.fields["rubro"].queryset.filter(tipo="INGRESO", acepta_movimiento=True)
        else:
            del self.fields["rubro"]


class ConciliacionForm(BaseModelForm):
    class Meta:
        model = Conciliacion
        fields = ["cuenta_bancaria", "anio", "mes", "saldo_extracto"]


class CertificadoForm(BaseForm):
    tercero = forms.ModelChoiceField(queryset=Tercero.objects.all())
    anio = forms.IntegerField(label="Año gravable", min_value=2000, max_value=2100)
