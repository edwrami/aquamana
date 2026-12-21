from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from core.choices import ESTRATOS, RESIDENCIAL, USOS


class Tarifa(models.Model):
    """Tarifa por clase de uso (y estrato en residencial), con vigencia.

    porcentaje: negativo = subsidio (estratos 1, 2, 3); positivo = contribución (5, 6, comercial, industrial).
    """

    nombre = models.CharField(max_length=100)
    uso = models.CharField(max_length=15, choices=USOS, default=RESIDENCIAL)
    estrato = models.PositiveSmallIntegerField(choices=ESTRATOS, null=True, blank=True)
    vigente_desde = models.DateField("Vigente desde", default=timezone.localdate)
    activa = models.BooleanField(default=True)
    cf_acueducto = models.DecimalField("Cargo fijo acueducto", max_digits=12, decimal_places=2)
    m3_acueducto = models.DecimalField("Valor m³ acueducto", max_digits=12, decimal_places=2)
    cf_alcantarillado = models.DecimalField("Cargo fijo alcantarillado", max_digits=12, decimal_places=2)
    m3_alcantarillado = models.DecimalField("Valor m³ alcantarillado", max_digits=12, decimal_places=2)
    porcentaje = models.DecimalField(
        "Subsidio (-) / contribución (+) %", max_digits=6, decimal_places=2, default=Decimal("0"),
        help_text="Ej: -50 para subsidio del 50 %; 50 para contribución del 50 %.")

    class Meta:
        ordering = ["uso", "estrato", "-vigente_desde"]
        verbose_name = "tarifa"
        verbose_name_plural = "tarifas"

    def __str__(self):
        return f"{self.nombre} ({self.vigente_desde:%d/%m/%Y})"

    @property
    def clase(self):
        return f"Estrato {self.estrato}" if self.uso == RESIDENCIAL else self.get_uso_display()

    def clean(self):
        if self.uso == RESIDENCIAL and not self.estrato:
            raise ValidationError({"estrato": "La tarifa residencial requiere estrato."})
        if self.uso != RESIDENCIAL:
            self.estrato = None
        if not Decimal("-100") <= (self.porcentaje or 0) <= Decimal("100"):
            raise ValidationError({"porcentaje": "Debe estar entre -100 y 100."})

    @classmethod
    def para(cls, uso, estrato, fecha=None):
        fecha = fecha or timezone.localdate()
        qs = cls.objects.filter(activa=True, uso=uso, vigente_desde__lte=fecha)
        qs = qs.filter(estrato=estrato) if uso == RESIDENCIAL else qs.filter(estrato__isnull=True)
        return qs.order_by("-vigente_desde").first()
