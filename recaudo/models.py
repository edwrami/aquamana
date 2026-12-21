from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class PuntoRecaudo(models.Model):
    TIPOS = [("CAJA", "Caja de la empresa"), ("BANCO", "Banco"), ("CORRESPONSAL", "Corresponsal / convenio"),
             ("ELECTRONICO", "Pago electrónico (PSE)")]
    nombre = models.CharField(max_length=100)
    tipo = models.CharField(max_length=15, choices=TIPOS, default="CAJA")
    numero_cuenta = models.CharField("Cuenta bancaria", max_length=40, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "punto de recaudo"
        verbose_name_plural = "puntos de recaudo"

    def __str__(self):
        return self.nombre


class Pago(models.Model):
    MEDIOS = [("EFECTIVO", "Efectivo"), ("TRANSFERENCIA", "Transferencia"), ("CONSIGNACION", "Consignación"),
              ("TARJETA", "Tarjeta débito/crédito"), ("PSE", "PSE"), ("CHEQUE", "Cheque")]
    APLICADO, ANULADO = "APLICADO", "ANULADO"
    ESTADOS = [(APLICADO, "Aplicado"), (ANULADO, "Anulado")]

    numero = models.CharField("Recibo", max_length=30, unique=True)
    suscriptor = models.ForeignKey("suscriptores.Suscriptor", on_delete=models.PROTECT, related_name="pagos")
    factura = models.ForeignKey("facturacion.Factura", on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="pagos_referenciados", help_text="Factura presentada (referencia).")
    fecha = models.DateField(default=timezone.localdate)
    valor = models.DecimalField(max_digits=14, decimal_places=2)
    medio = models.CharField("Medio de pago", max_length=15, choices=MEDIOS, default="EFECTIVO")
    punto = models.ForeignKey(PuntoRecaudo, on_delete=models.PROTECT, verbose_name="Punto de recaudo")
    referencia = models.CharField("Referencia / aprobación", max_length=60, blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default=APLICADO)
    abono_saldo_favor = models.DecimalField("Excedente a saldo a favor", max_digits=14, decimal_places=2,
                                            default=Decimal("0"))
    observacion = models.CharField(max_length=255, blank=True)
    comprobante = models.ForeignKey("contabilidad.Comprobante", on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    registrado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "pago"
        verbose_name_plural = "pagos"

    def __str__(self):
        return self.numero


class AplicacionPago(models.Model):
    pago = models.ForeignKey(Pago, on_delete=models.CASCADE, related_name="aplicaciones")
    factura = models.ForeignKey("facturacion.Factura", on_delete=models.PROTECT, related_name="aplicaciones")
    valor = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        verbose_name = "aplicación de pago"
        verbose_name_plural = "aplicaciones de pago"
