from django.conf import settings
from django.db import models


class ConsultaIA(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    fecha = models.DateTimeField(auto_now_add=True)
    pregunta = models.TextField()
    respuesta = models.TextField(blank=True)
    proveedor = models.CharField(max_length=40, blank=True)
    consultas = models.JSONField("Consultas ejecutadas", default=list, blank=True)
    tokens_entrada = models.PositiveIntegerField(default=0)
    tokens_salida = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "consulta al asistente"
        verbose_name_plural = "consultas al asistente"

    def __str__(self):
        return f"{self.fecha:%Y-%m-%d %H:%M} {self.usuario}: {self.pregunta[:60]}"
