from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class AcuerdoPago(models.Model):
    ESTADOS = [("VIGENTE", "Vigente"), ("CUMPLIDO", "Cuotas facturadas"), ("ANULADO", "Anulado")]
    numero = models.CharField("Número", max_length=30, unique=True)
    suscriptor = models.ForeignKey("suscriptores.Suscriptor", on_delete=models.PROTECT, related_name="acuerdos")
    fecha = models.DateField(default=timezone.localdate)
    deuda_total = models.DecimalField("Deuda total", max_digits=14, decimal_places=2)
    cuota_inicial = models.DecimalField("Cuota inicial", max_digits=14, decimal_places=2, default=Decimal("0"))
    valor_financiado = models.DecimalField("Valor financiado", max_digits=14, decimal_places=2)
    numero_cuotas = models.PositiveSmallIntegerField("Número de cuotas")
    tasa_interes = models.DecimalField("Interés mensual (%)", max_digits=5, decimal_places=2, default=Decimal("0"))
    valor_cuota = models.DecimalField("Valor cuota", max_digits=14, decimal_places=2)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="VIGENTE")
    facturas = models.ManyToManyField("facturacion.Factura", related_name="acuerdos", blank=True)
    observaciones = models.TextField(blank=True)
    comprobante = models.ForeignKey("contabilidad.Comprobante", on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "acuerdo de pago"
        verbose_name_plural = "acuerdos de pago"

    def __str__(self):
        return self.numero

    @property
    def cuotas_facturadas(self):
        return self.cuotas.filter(factura__isnull=False).count()


class CuotaAcuerdo(models.Model):
    acuerdo = models.ForeignKey(AcuerdoPago, on_delete=models.CASCADE, related_name="cuotas")
    numero = models.PositiveSmallIntegerField()
    capital = models.DecimalField(max_digits=14, decimal_places=2)
    interes = models.DecimalField("Interés", max_digits=14, decimal_places=2)
    valor = models.DecimalField(max_digits=14, decimal_places=2)
    saldo_capital = models.DecimalField("Saldo de capital", max_digits=14, decimal_places=2)
    factura = models.ForeignKey("facturacion.Factura", on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="cuotas_acuerdo")

    class Meta:
        ordering = ["acuerdo", "numero"]
        unique_together = [("acuerdo", "numero")]
        verbose_name = "cuota de acuerdo"
