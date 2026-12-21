from django import forms
from django.forms import inlineformset_factory

from core.forms import BaseForm, BaseModelForm, EstiloBootstrapMixin

from .models import Activo, DocumentoAlmacen, ItemDocumento, MovimientoActivo

CAMPOS_TIPO = {
    "ENTRADA_COMPRA": ["fecha", "bodega", "tercero", "factura_proveedor", "contrato", "vencimiento_pago",
                       "conceptos_retencion", "registro_presupuestal", "observacion"],
    "ENTRADA_DONACION": ["fecha", "bodega", "tercero", "factura_proveedor", "cuenta_contrapartida", "observacion"],
    "DEVOLUCION": ["fecha", "bodega", "dependencia", "recibe", "cuenta_contrapartida", "observacion"],
    "SALIDA_CONSUMO": ["fecha", "bodega", "dependencia", "recibe", "cuenta_contrapartida", "observacion"],
    "SALIDA_ORDEN": ["fecha", "bodega", "orden", "recibe", "cuenta_contrapartida", "observacion"],
    "TRASLADO": ["fecha", "bodega", "bodega_destino", "recibe", "observacion"],
    "BAJA": ["fecha", "bodega", "recibe", "cuenta_contrapartida", "observacion"],
    "AJUSTE_POS": ["fecha", "bodega", "cuenta_contrapartida", "observacion"],
    "AJUSTE_NEG": ["fecha", "bodega", "cuenta_contrapartida", "observacion"],
}


def documento_form(tipo, presupuesto):
    campos = list(CAMPOS_TIPO[tipo])
    if not presupuesto and "registro_presupuestal" in campos:
        campos.remove("registro_presupuestal")

    class DocumentoForm(BaseModelForm):
        class Meta:
            model = DocumentoAlmacen
            fields = campos
            widgets = {"conceptos_retencion": forms.CheckboxSelectMultiple}

        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            if "conceptos_retencion" in self.fields:
                self.fields["conceptos_retencion"].widget.attrs["class"] = "list-unstyled small"
            if "registro_presupuestal" in self.fields:
                self.fields["registro_presupuestal"].queryset = self.fields["registro_presupuestal"].queryset.filter(
                    estado="VIGENTE")
            if "bodega" in self.fields:
                self.fields["bodega"].queryset = self.fields["bodega"].queryset.filter(activa=True)
            if "bodega_destino" in self.fields:
                self.fields["bodega_destino"].required = True
            if tipo == "ENTRADA_COMPRA":
                self.fields["tercero"].required = True
                self.fields["factura_proveedor"].required = True
            if tipo == "SALIDA_ORDEN":
                self.fields["orden"].required = True
    return DocumentoForm


class ItemForm(EstiloBootstrapMixin, forms.ModelForm):
    class Meta:
        model = ItemDocumento
        fields = ["material", "cantidad", "costo_unitario", "iva_pct"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["material"].queryset = self.fields["material"].queryset.filter(activo=True).exclude(
            tipo_bien="SERVICIO")
        self.fields["costo_unitario"].required = False
        self.fields["iva_pct"].required = False
        for f in self.fields.values():
            f.widget.attrs["class"] = f.widget.attrs.get("class", "") + " form-control-sm"


ItemsFormSet = inlineformset_factory(DocumentoAlmacen, ItemDocumento, form=ItemForm, extra=6, can_delete=True)


class ActivoForm(BaseModelForm):
    class Meta:
        model = Activo
        exclude = ["estado"]


class MovimientoActivoForm(BaseModelForm):
    class Meta:
        model = MovimientoActivo
        fields = ["tipo", "fecha", "responsable", "dependencia", "acta", "observacion"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["tipo"].choices = [c for c in self.fields["tipo"].choices if c[0] not in ("INGRESO", "BAJA")]


class BajaActivoForm(BaseForm):
    fecha = forms.DateField()
    acta = forms.CharField(label="Acta / resolución de baja", max_length=60)
    observacion = forms.CharField(label="Motivo", widget=forms.Textarea, required=False)


class PeriodoForm(BaseForm):
    anio = forms.IntegerField(label="Año", min_value=2000, max_value=2100)
    mes = forms.IntegerField(min_value=1, max_value=12)
