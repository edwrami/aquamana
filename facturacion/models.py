from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class Factura(models.Model):
    PENDIENTE, PARCIAL, PAGADA, FINANCIADA, ANULADA = "PENDIENTE", "PARCIAL", "PAGADA", "FINANCIADA", "ANULADA"
    ESTADOS = [(PENDIENTE, "Pendiente"), (PARCIAL, "Abono parcial"), (PAGADA, "Pagada"),
               (FINANCIADA, "Financiada (acuerdo)"), (ANULADA, "Anulada")]

    numero = models.CharField("Número", max_length=30, unique=True)
    suscriptor = models.ForeignKey("suscriptores.Suscriptor", on_delete=models.PROTECT, related_name="facturas")
    periodo = models.ForeignKey("lecturas.Periodo", on_delete=models.PROTECT, related_name="facturas")
    lectura = models.ForeignKey("lecturas.Lectura", on_delete=models.SET_NULL, null=True, blank=True)
    fecha_emision = models.DateField("Fecha de emisión")
    fecha_vencimiento = models.DateField("Pago oportuno")
    consumo_m3 = models.PositiveIntegerField("Consumo (m³)", default=0)
    tipo_consumo = models.CharField(max_length=10, default="LEIDO")
    total_mes = models.DecimalField("Valor del mes", max_digits=14, decimal_places=2, default=Decimal("0"))
    deuda_anterior = models.DecimalField("Deuda anterior", max_digits=14, decimal_places=2, default=Decimal("0"))
    total_pagar = models.DecimalField("Total a pagar", max_digits=14, decimal_places=2, default=Decimal("0"))
    saldo = models.DecimalField("Saldo pendiente", max_digits=14, decimal_places=2, default=Decimal("0"))
    estado = models.CharField(max_length=12, choices=ESTADOS, default=PENDIENTE)
    comprobante = models.ForeignKey("contabilidad.Comprobante", on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    motivo_anulacion = models.CharField("Motivo de anulación", max_length=255, blank=True)
    creada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-periodo__anio", "-periodo__mes", "suscriptor__codigo"]
        verbose_name = "factura"
        verbose_name_plural = "facturas"
        indexes = [models.Index(fields=["estado", "fecha_vencimiento"])]

    def __str__(self):
        return self.numero

    @property
    def vencida(self):
        return self.estado in (self.PENDIENTE, self.PARCIAL) and self.fecha_vencimiento < timezone.localdate()

    @property
    def dias_mora(self):
        return max((timezone.localdate() - self.fecha_vencimiento).days, 0) if self.vencida else 0

    def actualizar_estado(self):
        if self.estado in (self.ANULADA, self.FINANCIADA):
            return
        if self.saldo <= 0:
            self.saldo = Decimal("0")
            self.estado = self.PAGADA
        elif self.saldo < self.total_mes:
            self.estado = self.PARCIAL
        else:
            self.estado = self.PENDIENTE


class DetalleFactura(models.Model):
    TIPOS = [
        ("CF_ACU", "Cargo fijo acueducto"), ("BAS_ACU", "Consumo básico acueducto"),
        ("COM_ACU", "Consumo complementario acueducto"), ("SUN_ACU", "Consumo suntuario acueducto"),
        ("CF_ALC", "Cargo fijo alcantarillado"), ("BAS_ALC", "Consumo básico alcantarillado"),
        ("COM_ALC", "Consumo complementario alcantarillado"), ("SUN_ALC", "Consumo suntuario alcantarillado"),
        ("CF_ASE", "Aseo cargo fijo"), ("VAR_ASE", "Aseo cargo variable"), ("APR_ASE", "Aseo aprovechamiento"),
        ("ASEO_TERCERO", "Aseo (recaudo para el prestador)"),
        ("SUBSIDIO", "Subsidio"), ("CONTRIBUCION", "Contribución de solidaridad"),
        ("INTERES_MORA", "Intereses de mora"), ("CUOTA_CAPITAL", "Cuota acuerdo de pago (capital)"),
        ("CUOTA_INTERES", "Cuota acuerdo de pago (interés)"), ("CARGO_ADICIONAL", "Otros cobros"),
        ("SALDO_FAVOR", "Saldo a favor aplicado"),
    ]
    factura = models.ForeignKey(Factura, on_delete=models.CASCADE, related_name="detalles")
    tipo = models.CharField(max_length=20, choices=TIPOS)
    concepto = models.CharField(max_length=150)
    cantidad = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("1"))
    valor_unitario = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    valor = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ["id"]
        verbose_name = "detalle de factura"

    def __str__(self):
        return f"{self.concepto}: {self.valor}"


class CargoAdicional(models.Model):
    """Cobros no periódicos que se incluyen en la siguiente factura (reconexión, materiales, conexión...)."""

    suscriptor = models.ForeignKey("suscriptores.Suscriptor", on_delete=models.PROTECT,
                                   related_name="cargos_adicionales")
    concepto = models.CharField(max_length=150)
    valor = models.DecimalField(max_digits=14, decimal_places=2)
    fecha = models.DateField(default=timezone.localdate)
    factura = models.ForeignKey(Factura, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="cargos", editable=False)
    orden = models.ForeignKey("operaciones.OrdenTrabajo", on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="cargos")
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   editable=False)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "cargo adicional"
        verbose_name_plural = "cargos adicionales"

    def __str__(self):
        return f"{self.concepto} - {self.suscriptor.codigo}"

    @property
    def facturado(self):
        return self.factura_id is not None
