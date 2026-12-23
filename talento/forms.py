from django import forms

from core.forms import BaseForm, BaseModelForm

from . import services
from .models import Ausencia, Contrato, EventoSST, Evaluacion


class AusenciaForm(BaseModelForm):
    class Meta:
        model = Ausencia
        fields = ["empleado", "tipo", "fecha_inicio", "fecha_fin", "sabado_habil", "es_prorroga", "dias_previos",
                  "entidad", "numero_soporte", "soporte", "observacion", "recobrado"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        from nomina.models import Empleado
        self.fields["empleado"].queryset = Empleado.objects.filter(activo=True).select_related("tercero")
        if self.instance.pk and self.instance.estado == "EN_NOMINA":
            for f in ("empleado", "tipo", "fecha_inicio", "fecha_fin", "sabado_habil", "es_prorroga", "dias_previos"):
                self.fields[f].disabled = True
                self.fields[f].help_text = "Ya está en la nómina: no se puede cambiar."

    def clean(self):
        d = super().clean()
        ini, fin, emp = d.get("fecha_inicio"), d.get("fecha_fin"), d.get("empleado")
        if ini and fin and fin < ini:
            raise forms.ValidationError("La fecha final no puede ser anterior a la inicial.")
        if ini and fin and emp:
            prueba = Ausencia(pk=self.instance.pk, empleado=emp, fecha_inicio=ini, fecha_fin=fin)
            otra = services.solapada(prueba)
            if otra:
                raise forms.ValidationError(f"Se cruza con otra situación registrada: {otra}.")
        if d.get("tipo") not in ("INC_GENERAL", "INC_LABORAL"):
            d["es_prorroga"], d["dias_previos"] = False, 0
        if d.get("es_prorroga") and not d.get("dias_previos"):
            self.add_error("dias_previos", "Escriba cuántos días de incapacidad lleva acumulados.")
        return d


class ContratoForm(BaseModelForm):
    class Meta:
        model = Contrato
        fields = "__all__"

    def clean(self):
        d = super().clean()
        if d.get("fecha_fin") and d.get("fecha_inicio") and d["fecha_fin"] < d["fecha_inicio"]:
            raise forms.ValidationError("La terminación no puede ser anterior al inicio.")
        if d.get("tipo") == "FIJO" and not d.get("fecha_fin"):
            self.add_error("fecha_fin", "El contrato a término fijo debe tener fecha de terminación.")
        return d


class EvaluacionForm(BaseModelForm):
    class Meta:
        model = Evaluacion
        fields = "__all__"

    def clean(self):
        d = super().clean()
        for f in ("compromisos", "competencias", "peso_compromisos"):
            v = d.get(f)
            if v is not None and not 0 <= v <= 100:
                self.add_error(f, "Debe estar entre 0 y 100.")
        return d


class EventoSSTForm(BaseModelForm):
    class Meta:
        model = EventoSST
        fields = "__all__"


class EnviarNominaForm(BaseForm):
    periodo = forms.ModelChoiceField(queryset=None, label="Periodo de nómina")

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        from nomina.models import PeriodoNomina
        self.fields["periodo"].queryset = PeriodoNomina.objects.filter(estado__in=("ABIERTO", "LIQUIDADO"))


class CertificadoForm(BaseForm):
    dirigido = forms.CharField(label="Dirigido a", initial="A quien interese", max_length=150)
    incluir_salario = forms.BooleanField(label="Incluir el salario", required=False, initial=True)
    incluir_funciones = forms.BooleanField(label="Incluir las funciones del cargo", required=False)
