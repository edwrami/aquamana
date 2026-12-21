from core.forms import BaseModelForm

from .models import PQR


class PQRForm(BaseModelForm):
    class Meta:
        model = PQR
        fields = ["tipo", "causal", "medio", "suscriptor", "factura", "nombre_solicitante", "documento_solicitante",
                  "telefono", "email", "direccion", "descripcion", "responsable", "estado"]


class RespuestaForm(BaseModelForm):
    class Meta:
        model = PQR
        fields = ["estado", "decision", "respuesta", "fecha_notificacion"]

    def clean(self):
        d = super().clean()
        if d.get("estado") in ("RESPONDIDA", "CERRADA") and not d.get("respuesta"):
            self.add_error("respuesta", "Escriba la respuesta para marcarla como respondida.")
        return d
