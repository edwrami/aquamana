"""Tesorería: bancos, retenciones, cuentas por pagar, egresos, recibos de caja y conciliación bancaria."""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Sum
from django.utils import timezone

CERO = Decimal("0")


class CuentaBancaria(models.Model):
    TIPOS = [("AHORROS", "Ahorros"), ("CORRIENTE", "Corriente"), ("CAJA", "Caja / efectivo")]
    banco = models.CharField(max_length=80)
    numero = models.CharField("Número de cuenta", max_length=40)
    tipo = models.CharField(max_length=10, choices=TIPOS, default="AHORROS")
    nombre = models.CharField("Nombre interno", max_length=100, blank=True,
                              help_text="Ej.: Recaudo acueducto, Pagos generales, Convenio FSRI.")
    cuenta_contable = models.ForeignKey("contabilidad.CuentaContable", on_delete=models.PROTECT, related_name="+")
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["banco", "numero"]
        verbose_name = "cuenta bancaria"
        verbose_name_plural = "cuentas bancarias y cajas"

    def __str__(self):
        return f"{self.banco} {self.get_tipo_display()} {self.numero}" + (f" ({self.nombre})" if self.nombre else "")


class ConceptoRetencion(models.Model):
    """Tabla de retenciones editable por el administrador (bases en UVT y tarifas cambian por ley)."""

    IMPUESTOS = [("RENTA", "Retención en la fuente (renta)"), ("IVA", "Retención de IVA"),
                 ("ICA", "Retención de ICA")]
    BASES = [("SUBTOTAL", "Sobre el valor antes de IVA"), ("IVA", "Sobre el valor del IVA")]
    codigo = models.CharField("Código", max_length=20, unique=True)
    nombre = models.CharField(max_length=150)
    impuesto = models.CharField(max_length=6, choices=IMPUESTOS, default="RENTA")
    base_sobre = models.CharField("Se calcula", max_length=10, choices=BASES, default="SUBTOTAL")
    base_minima_uvt = models.DecimalField("Base mínima (UVT)", max_digits=10, decimal_places=2, default=CERO)
    tarifa_declarante = models.DecimalField("Tarifa declarante / general (%)", max_digits=7, decimal_places=4)
    tarifa_no_declarante = models.DecimalField("Tarifa persona natural no declarante (%)", max_digits=7,
                                               decimal_places=4, null=True, blank=True)
    tarifa_juridica = models.DecimalField("Tarifa persona jurídica (%)", max_digits=7, decimal_places=4,
                                          null=True, blank=True, help_text="Vacío = tarifa declarante.")
    cuenta = models.ForeignKey("contabilidad.CuentaContable", on_delete=models.PROTECT, null=True, blank=True,
                               related_name="+", help_text="Vacío = RETEFUENTE / RETEIVA / RETEICA.")
    norma = models.CharField("Norma", max_length=150, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["impuesto", "codigo"]
        verbose_name = "concepto de retención"
        verbose_name_plural = "conceptos de retención"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

    def tarifa_para(self, tercero):
        if tercero.tipo_persona == "JURIDICA" and self.tarifa_juridica is not None:
            return self.tarifa_juridica
        if tercero.tipo_persona == "NATURAL" and not tercero.declarante_renta and self.tarifa_no_declarante is not None:
            return self.tarifa_no_declarante
        return self.tarifa_declarante


class CuentaPorPagar(models.Model):
    TIPOS = [("COMPRA", "Compra de bienes"), ("SERVICIO", "Servicios"), ("HONORARIOS", "Honorarios"),
             ("ARRENDAMIENTO", "Arrendamientos"), ("OBRA", "Contrato de obra"), ("SERVICIOS_PUBLICOS", "Servicios públicos"),
             ("IMPUESTO", "Impuestos y contribuciones"), ("NOMINA", "Nómina y aportes"), ("OTRO", "Otro")]
    ESTADOS = [("CAUSADA", "Causada (por pagar)"), ("PARCIAL", "Pagada parcialmente"), ("PAGADA", "Pagada"),
               ("ANULADA", "Anulada")]
    numero = models.CharField("Número", max_length=30, unique=True, editable=False)
    tipo = models.CharField(max_length=20, choices=TIPOS, default="SERVICIO")
    tercero = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, related_name="cuentas_por_pagar")
    fecha = models.DateField("Fecha de causación", default=timezone.localdate)
    vencimiento = models.DateField(null=True, blank=True)
    documento_soporte = models.CharField("Factura / documento soporte", max_length=60)
    descripcion = models.CharField("Concepto", max_length=255)
    cuenta_debito = models.ForeignKey("contabilidad.CuentaContable", on_delete=models.PROTECT, related_name="+",
                                      verbose_name="Cuenta de gasto, costo o activo")
    subtotal = models.DecimalField("Valor antes de IVA", max_digits=16, decimal_places=2)
    iva = models.DecimalField("IVA", max_digits=16, decimal_places=2, default=CERO)
    iva_descontable = models.BooleanField("IVA descontable", default=False,
                                          help_text="Solo si la empresa es responsable de IVA y el bien/servicio "
                                                    "se relaciona con actividades gravadas.")
    conceptos_retencion = models.ManyToManyField(ConceptoRetencion, blank=True,
                                                 verbose_name="Retenciones a practicar")
    total_retenciones = models.DecimalField(max_digits=16, decimal_places=2, default=CERO, editable=False)
    neto_pagar = models.DecimalField("Neto a pagar", max_digits=16, decimal_places=2, default=CERO, editable=False)
    pagado = models.DecimalField(max_digits=16, decimal_places=2, default=CERO, editable=False)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="CAUSADA", editable=False)
    registro_presupuestal = models.ForeignKey("presupuesto.RegistroPresupuestal", on_delete=models.PROTECT,
                                              null=True, blank=True, related_name="cuentas_por_pagar",
                                              verbose_name="Registro presupuestal (RP)")
    rubro = models.ForeignKey("presupuesto.Rubro", on_delete=models.PROTECT, null=True, blank=True,
                              related_name="+", verbose_name="Rubro presupuestal")
    comprobante = models.ForeignKey("contabilidad.Comprobante", on_delete=models.SET_NULL, null=True,
                                    blank=True, related_name="+", editable=False)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   editable=False)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "cuenta por pagar"
        verbose_name_plural = "cuentas por pagar"

    def __str__(self):
        return f"{self.numero} {self.tercero.nombre}"

    @property
    def total(self):
        return self.subtotal + self.iva

    @property
    def saldo(self):
        return self.neto_pagar - self.pagado


class RetencionPracticada(models.Model):
    cuenta_por_pagar = models.ForeignKey(CuentaPorPagar, on_delete=models.CASCADE, related_name="retenciones")
    concepto = models.ForeignKey(ConceptoRetencion, on_delete=models.PROTECT)
    base = models.DecimalField(max_digits=16, decimal_places=2)
    tarifa = models.DecimalField(max_digits=7, decimal_places=4)
    valor = models.DecimalField(max_digits=16, decimal_places=2)

    class Meta:
        verbose_name = "retención practicada"
        verbose_name_plural = "retenciones practicadas"


class Egreso(models.Model):
    MEDIOS = [("TRANSFERENCIA", "Transferencia electrónica"), ("CHEQUE", "Cheque"), ("EFECTIVO", "Efectivo"),
              ("PSE", "PSE / débito automático"), ("NOTA_DEBITO", "Nota débito bancaria")]
    ESTADOS = [("PAGADO", "Pagado"), ("ANULADO", "Anulado")]
    numero = models.CharField("Comprobante de egreso", max_length=30, unique=True, editable=False)
    fecha = models.DateField(default=timezone.localdate)
    tercero = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, related_name="egresos")
    cuenta_bancaria = models.ForeignKey(CuentaBancaria, on_delete=models.PROTECT, verbose_name="Cuenta de pago")
    medio = models.CharField("Medio de pago", max_length=15, choices=MEDIOS, default="TRANSFERENCIA")
    numero_cheque = models.CharField("No. cheque / transacción", max_length=40, blank=True)
    concepto = models.CharField(max_length=255)
    valor = models.DecimalField(max_digits=16, decimal_places=2, default=CERO, editable=False)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="PAGADO", editable=False)
    comprobante = models.ForeignKey("contabilidad.Comprobante", on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+", editable=False)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   editable=False)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "comprobante de egreso"
        verbose_name_plural = "comprobantes de egreso"

    def __str__(self):
        return f"{self.numero} {self.tercero.nombre}"


class DetalleEgreso(models.Model):
    egreso = models.ForeignKey(Egreso, on_delete=models.CASCADE, related_name="detalle")
    cuenta_por_pagar = models.ForeignKey(CuentaPorPagar, on_delete=models.PROTECT, related_name="pagos")
    valor = models.DecimalField(max_digits=16, decimal_places=2)


class ReciboCaja(models.Model):
    """Ingresos de tesorería distintos al recaudo de facturas (rendimientos, aportes, convenios, FSRI...)."""

    ESTADOS = [("APLICADO", "Aplicado"), ("ANULADO", "Anulado")]
    numero = models.CharField(max_length=30, unique=True, editable=False)
    fecha = models.DateField(default=timezone.localdate)
    tercero = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT)
    cuenta_bancaria = models.ForeignKey(CuentaBancaria, on_delete=models.PROTECT, verbose_name="Ingresa a")
    cuenta_credito = models.ForeignKey("contabilidad.CuentaContable", on_delete=models.PROTECT, related_name="+",
                                       verbose_name="Cuenta de ingreso o cuenta por cobrar")
    rubro = models.ForeignKey("presupuesto.Rubro", on_delete=models.PROTECT, null=True, blank=True,
                              related_name="+", verbose_name="Rubro de ingreso")
    concepto = models.CharField(max_length=255)
    valor = models.DecimalField(max_digits=16, decimal_places=2)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="APLICADO", editable=False)
    comprobante = models.ForeignKey("contabilidad.Comprobante", on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+", editable=False)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   editable=False)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "recibo de caja"
        verbose_name_plural = "recibos de caja (otros ingresos)"

    def __str__(self):
        return f"{self.numero} {self.concepto}"


class Conciliacion(models.Model):
    ESTADOS = [("ABIERTA", "En proceso"), ("CERRADA", "Cerrada")]
    cuenta_bancaria = models.ForeignKey(CuentaBancaria, on_delete=models.PROTECT, related_name="conciliaciones")
    anio = models.PositiveIntegerField("Año")
    mes = models.PositiveSmallIntegerField()
    saldo_extracto = models.DecimalField("Saldo final según extracto", max_digits=16, decimal_places=2, default=CERO)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="ABIERTA")
    elaboro = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                editable=False)

    class Meta:
        unique_together = [("cuenta_bancaria", "anio", "mes")]
        ordering = ["-anio", "-mes"]
        verbose_name = "conciliación bancaria"
        verbose_name_plural = "conciliaciones bancarias"

    def __str__(self):
        return f"Conciliación {self.cuenta_bancaria} {self.anio}-{self.mes:02d}"


class LineaExtracto(models.Model):
    conciliacion = models.ForeignKey(Conciliacion, on_delete=models.CASCADE, related_name="lineas")
    fecha = models.DateField()
    descripcion = models.CharField(max_length=255, blank=True)
    referencia = models.CharField(max_length=60, blank=True)
    valor = models.DecimalField(max_digits=16, decimal_places=2, help_text="Positivo = consignación, negativo = retiro.")
    movimiento = models.OneToOneField("contabilidad.Movimiento", on_delete=models.SET_NULL, null=True, blank=True,
                                      related_name="linea_extracto")

    class Meta:
        ordering = ["fecha", "id"]


class MovimientoConciliado(models.Model):
    """Movimientos contables del banco marcados como conciliados en un periodo."""

    conciliacion = models.ForeignKey(Conciliacion, on_delete=models.CASCADE, related_name="conciliados")
    movimiento = models.OneToOneField("contabilidad.Movimiento", on_delete=models.CASCADE, related_name="conciliado")
