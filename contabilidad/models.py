from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Sum
from django.utils import timezone


class CuentaContable(models.Model):
    NATURALEZAS = [("D", "Débito"), ("C", "Crédito")]
    codigo = models.CharField("Código", max_length=20, unique=True)
    nombre = models.CharField(max_length=200)
    naturaleza = models.CharField(max_length=1, choices=NATURALEZAS)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["codigo"]
        verbose_name = "cuenta contable (PUC)"
        verbose_name_plural = "cuentas contables (PUC)"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"


class Comprobante(models.Model):
    TIPOS = [("FACTURACION", "Facturación"), ("RECAUDO", "Recaudo"), ("FINANCIACION", "Acuerdo de pago"),
             ("AJUSTE", "Ajuste / nota"), ("EGRESO", "Egreso"), ("ANULACION", "Anulación")]
    tipo = models.CharField(max_length=15, choices=TIPOS)
    numero = models.CharField("Número", max_length=30, unique=True)
    fecha = models.DateField(default=timezone.localdate)
    descripcion = models.CharField("Descripción", max_length=255)
    referencia = models.CharField("Documento soporte", max_length=60, blank=True)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "comprobante contable"
        verbose_name_plural = "comprobantes contables"

    def __str__(self):
        return f"{self.numero} - {self.descripcion}"

    @property
    def total_debito(self):
        return self.movimientos.aggregate(t=Sum("debito"))["t"] or Decimal("0")

    @property
    def total_credito(self):
        return self.movimientos.aggregate(t=Sum("credito"))["t"] or Decimal("0")

    @property
    def cuadrado(self):
        return self.total_debito == self.total_credito


class Movimiento(models.Model):
    comprobante = models.ForeignKey(Comprobante, on_delete=models.CASCADE, related_name="movimientos")
    cuenta = models.ForeignKey(CuentaContable, on_delete=models.PROTECT, related_name="movimientos")
    tercero = models.CharField(max_length=200, blank=True)
    detalle = models.CharField(max_length=200, blank=True)
    debito = models.DecimalField("Débito", max_digits=16, decimal_places=2, default=Decimal("0"))
    credito = models.DecimalField("Crédito", max_digits=16, decimal_places=2, default=Decimal("0"))

    class Meta:
        verbose_name = "movimiento contable"
        verbose_name_plural = "movimientos contables"

    def __str__(self):
        return f"{self.cuenta.codigo} D:{self.debito} C:{self.credito}"
