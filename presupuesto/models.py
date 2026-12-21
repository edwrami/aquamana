"""Presupuesto público (Decreto 115 de 1996, compilado en el Decreto 1068 de 2015, Parte 8 Título 3).

Gastos: apropiación → CDP (disponibilidad) → RP (compromiso) → obligación (causación) → pago.
Ingresos: aforo → reconocimiento (facturación) → recaudo.
Se activa cuando la empresa marca «Maneja presupuesto público» (oficiales y mixtas; opcional para las demás).
"""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Sum
from django.utils import timezone

CERO = Decimal("0")


def _suma(qs, campo="valor"):
    return qs.aggregate(t=Sum(campo))["t"] or CERO


class Rubro(models.Model):
    TIPOS = [("INGRESO", "Ingreso"), ("GASTO", "Gasto")]
    anio = models.PositiveIntegerField("Vigencia")
    codigo = models.CharField("Código", max_length=40)
    nombre = models.CharField(max_length=255)
    tipo = models.CharField(max_length=7, choices=TIPOS)
    acepta_movimiento = models.BooleanField("Rubro de detalle", default=True,
                                            help_text="Los rubros agregadores solo suman.")
    fuente = models.CharField("Fuente de financiación", max_length=100, blank=True, default="Recursos propios")
    apropiacion_inicial = models.DecimalField("Apropiación / aforo inicial", max_digits=18, decimal_places=2,
                                              default=CERO)
    cuentas_contables = models.CharField(
        "Cuentas contables asociadas", max_length=255, blank=True,
        help_text="Prefijos separados por coma. En ingresos se usan para traer el reconocimiento desde la "
                  "contabilidad (ej.: 4321,1318).")

    class Meta:
        unique_together = [("anio", "codigo")]
        ordering = ["anio", "codigo"]
        verbose_name = "rubro presupuestal"
        verbose_name_plural = "rubros presupuestales"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

    # --------------------------------------------------------- ejecución (solo rubros de detalle)
    @property
    def modificaciones(self):
        qs = LineaModificacion.objects.filter(rubro=self, modificacion__estado="APROBADA")
        return _suma(qs, "credito") - _suma(qs, "contracredito")

    @property
    def definitiva(self):
        return self.apropiacion_inicial + self.modificaciones

    @property
    def disponibilidades(self):
        return _suma(LineaCDP.objects.filter(rubro=self, cdp__estado="VIGENTE")) - _suma(
            LineaCDP.objects.filter(rubro=self, cdp__estado="VIGENTE"), "liberado")

    @property
    def compromisos(self):
        qs = LineaRP.objects.filter(rubro=self, rp__estado="VIGENTE")
        return _suma(qs) - _suma(qs, "liberado")

    @property
    def obligaciones(self):
        return _suma(Obligacion.objects.filter(rubro=self, anulada=False))

    @property
    def pagos(self):
        return _suma(PagoPresupuestal.objects.filter(obligacion__rubro=self, anulado=False))

    @property
    def saldo_disponible(self):
        return self.definitiva - self.disponibilidades

    @property
    def reconocido(self):
        return _suma(EjecucionIngreso.objects.filter(rubro=self, tipo="RECONOCIMIENTO"))

    @property
    def recaudado(self):
        return _suma(EjecucionIngreso.objects.filter(rubro=self, tipo="RECAUDO"))


class Modificacion(models.Model):
    TIPOS = [("ADICION", "Adición"), ("REDUCCION", "Reducción"), ("TRASLADO", "Traslado (crédito / contracrédito)")]
    ESTADOS = [("BORRADOR", "Borrador"), ("APROBADA", "Aprobada"), ("ANULADA", "Anulada")]
    anio = models.PositiveIntegerField("Vigencia")
    numero = models.CharField(max_length=30, editable=False, blank=True)
    fecha = models.DateField(default=timezone.localdate)
    tipo = models.CharField(max_length=10, choices=TIPOS)
    acto_administrativo = models.CharField("Acto administrativo (acuerdo / resolución)", max_length=120)
    descripcion = models.TextField(blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="BORRADOR")

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "modificación presupuestal"
        verbose_name_plural = "modificaciones presupuestales"

    def __str__(self):
        return f"{self.numero or 'Borrador'} {self.get_tipo_display()} - {self.acto_administrativo}"


class LineaModificacion(models.Model):
    modificacion = models.ForeignKey(Modificacion, on_delete=models.CASCADE, related_name="lineas")
    rubro = models.ForeignKey(Rubro, on_delete=models.PROTECT)
    credito = models.DecimalField("Crédito / adición (+)", max_digits=18, decimal_places=2, default=CERO)
    contracredito = models.DecimalField("Contracrédito / reducción (−)", max_digits=18, decimal_places=2, default=CERO)


class CDP(models.Model):
    ESTADOS = [("VIGENTE", "Vigente"), ("ANULADO", "Anulado")]
    anio = models.PositiveIntegerField("Vigencia")
    numero = models.CharField(max_length=30, editable=False)
    fecha = models.DateField(default=timezone.localdate)
    objeto = models.TextField()
    dependencia = models.CharField("Dependencia solicitante", max_length=100, blank=True)
    solicitante = models.CharField(max_length=150, blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="VIGENTE", editable=False)
    expidio = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "certificado de disponibilidad presupuestal (CDP)"
        verbose_name_plural = "CDP"

    def __str__(self):
        return f"CDP {self.numero}"

    @property
    def valor(self):
        return _suma(self.lineas.all())

    @property
    def comprometido(self):
        qs = LineaRP.objects.filter(rp__cdp=self, rp__estado="VIGENTE")
        return _suma(qs) - _suma(qs, "liberado")

    @property
    def liberado(self):
        return _suma(self.lineas.all(), "liberado")

    @property
    def saldo(self):
        return self.valor - self.liberado - self.comprometido


class LineaCDP(models.Model):
    cdp = models.ForeignKey(CDP, on_delete=models.CASCADE, related_name="lineas")
    rubro = models.ForeignKey(Rubro, on_delete=models.PROTECT, limit_choices_to={"tipo": "GASTO",
                                                                               "acepta_movimiento": True})
    valor = models.DecimalField(max_digits=18, decimal_places=2)
    liberado = models.DecimalField(max_digits=18, decimal_places=2, default=CERO, editable=False)

    @property
    def saldo(self):
        qs = LineaRP.objects.filter(rp__cdp=self.cdp, rubro=self.rubro, rp__estado="VIGENTE")
        return self.valor - self.liberado - (_suma(qs) - _suma(qs, "liberado"))


class RegistroPresupuestal(models.Model):
    ESTADOS = [("VIGENTE", "Vigente"), ("ANULADO", "Anulado")]
    anio = models.PositiveIntegerField("Vigencia")
    numero = models.CharField(max_length=30, editable=False)
    fecha = models.DateField(default=timezone.localdate)
    cdp = models.ForeignKey(CDP, on_delete=models.PROTECT, related_name="registros", verbose_name="CDP")
    tercero = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, related_name="+")
    objeto = models.TextField()
    contrato = models.CharField("Contrato / orden / acto", max_length=80, blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="VIGENTE", editable=False)
    expidio = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "registro presupuestal (RP)"
        verbose_name_plural = "registros presupuestales (RP)"

    def __str__(self):
        return f"RP {self.numero} - {self.tercero.nombre}"

    @property
    def valor(self):
        return _suma(self.lineas.all()) - _suma(self.lineas.all(), "liberado")

    @property
    def obligado(self):
        return _suma(Obligacion.objects.filter(rp=self, anulada=False))

    @property
    def saldo(self):
        return self.valor - self.obligado


class LineaRP(models.Model):
    rp = models.ForeignKey(RegistroPresupuestal, on_delete=models.CASCADE, related_name="lineas")
    rubro = models.ForeignKey(Rubro, on_delete=models.PROTECT)
    valor = models.DecimalField(max_digits=18, decimal_places=2)
    liberado = models.DecimalField(max_digits=18, decimal_places=2, default=CERO, editable=False)


class Obligacion(models.Model):
    rp = models.ForeignKey(RegistroPresupuestal, on_delete=models.PROTECT, related_name="obligaciones")
    rubro = models.ForeignKey(Rubro, on_delete=models.PROTECT, related_name="+")
    cuenta_por_pagar = models.ForeignKey("tesoreria.CuentaPorPagar", on_delete=models.CASCADE,
                                         related_name="obligaciones")
    fecha = models.DateField(default=timezone.localdate)
    valor = models.DecimalField(max_digits=18, decimal_places=2)
    anulada = models.BooleanField(default=False)

    class Meta:
        verbose_name = "obligación presupuestal"
        verbose_name_plural = "obligaciones presupuestales"


class PagoPresupuestal(models.Model):
    obligacion = models.ForeignKey(Obligacion, on_delete=models.PROTECT, related_name="pagos")
    egreso = models.ForeignKey("tesoreria.Egreso", on_delete=models.CASCADE, related_name="pagos_presupuestales")
    fecha = models.DateField(default=timezone.localdate)
    valor = models.DecimalField(max_digits=18, decimal_places=2)
    anulado = models.BooleanField(default=False)


class EjecucionIngreso(models.Model):
    TIPOS = [("RECONOCIMIENTO", "Reconocimiento"), ("RECAUDO", "Recaudo")]
    rubro = models.ForeignKey(Rubro, on_delete=models.PROTECT, related_name="ejecucion_ingresos",
                              limit_choices_to={"tipo": "INGRESO"})
    fecha = models.DateField(default=timezone.localdate)
    tipo = models.CharField(max_length=15, choices=TIPOS)
    valor = models.DecimalField(max_digits=18, decimal_places=2)
    referencia = models.CharField("Documento / origen", max_length=80, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "ejecución de ingreso"
        verbose_name_plural = "ejecución de ingresos"


class PAC(models.Model):
    """Plan Anual Mensualizado de Caja: monto máximo mensual de pagos por rubro."""

    rubro = models.ForeignKey(Rubro, on_delete=models.CASCADE, related_name="pac", limit_choices_to={"tipo": "GASTO"})
    mes = models.PositiveSmallIntegerField()
    valor = models.DecimalField(max_digits=18, decimal_places=2, default=CERO)

    class Meta:
        unique_together = [("rubro", "mes")]
        ordering = ["rubro__codigo", "mes"]
        verbose_name = "PAC mensual"
        verbose_name_plural = "PAC (plan anual mensualizado de caja)"
