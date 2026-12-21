"""Tributos municipales (módulo opcional para alcaldías): impuesto predial unificado (Ley 44 de 1990, Ley 1450 de
2011 art. 23: tarifas entre 5 y 16 por mil) e industria y comercio con avisos y tableros (Ley 14 de 1983,
Decreto 1333 de 1986). Las tarifas, sobretasas, descuentos y fechas los fija el estatuto de rentas del municipio."""
from decimal import Decimal

from django.db import models
from django.db.models import Sum
from django.utils import timezone

CERO = Decimal("0")
DESTINOS = [("HABITACIONAL", "Habitacional"), ("COMERCIAL", "Comercial"), ("INDUSTRIAL", "Industrial"),
            ("LOTE", "Lote urbanizable no urbanizado / no edificado"), ("AGROPECUARIO", "Agropecuario / rural"),
            ("INSTITUCIONAL", "Institucional"), ("OTRO", "Otro")]


class ParametrosTributarios(models.Model):
    anio = models.PositiveIntegerField("Vigencia", unique=True)
    sobretasa_ambiental_por_mil = models.DecimalField("Sobretasa ambiental (por mil del avalúo)", max_digits=6,
                                                      decimal_places=3, default=Decimal("1.5"))
    sobretasa_bomberil_pct = models.DecimalField("Sobretasa bomberil (% del impuesto)", max_digits=6,
                                                 decimal_places=2, default=CERO)
    descuento_pronto_pago_pct = models.DecimalField("Descuento por pronto pago (%)", max_digits=5, decimal_places=2,
                                                    default=CERO)
    fecha_limite_descuento = models.DateField(null=True, blank=True)
    fecha_vencimiento_predial = models.DateField()
    fecha_vencimiento_ica = models.DateField()
    tasa_mora_anual = models.DecimalField("Tasa de interés moratorio anual (%)", max_digits=6, decimal_places=2,
                                          default=Decimal("25"),
                                          help_text="Art. 635 E.T.: tasa de usura vigente menos dos puntos.")
    avisos_tableros_pct = models.DecimalField("Avisos y tableros (% del ICA)", max_digits=5, decimal_places=2,
                                              default=Decimal("15"))
    acuerdo = models.CharField("Estatuto de rentas / acuerdo", max_length=150, blank=True)

    class Meta:
        ordering = ["-anio"]
        verbose_name = "parámetros tributarios"
        verbose_name_plural = "parámetros tributarios por vigencia"

    def __str__(self):
        return f"Parámetros {self.anio}"


class TarifaPredial(models.Model):
    anio = models.PositiveIntegerField("Vigencia")
    destino = models.CharField(max_length=15, choices=DESTINOS)
    estrato = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Vacío = todos.")
    avaluo_desde = models.DecimalField(max_digits=18, decimal_places=2, default=CERO)
    avaluo_hasta = models.DecimalField(max_digits=18, decimal_places=2, default=Decimal("999999999999"))
    tarifa_por_mil = models.DecimalField(max_digits=6, decimal_places=3)

    class Meta:
        ordering = ["anio", "destino", "avaluo_desde"]
        verbose_name = "tarifa predial"
        verbose_name_plural = "tarifas del impuesto predial"

    def __str__(self):
        return f"{self.anio} {self.get_destino_display()} {self.tarifa_por_mil}‰"


class Predio(models.Model):
    codigo_catastral = models.CharField("Número predial (IGAC)", max_length=40, unique=True)
    matricula = models.CharField("Matrícula inmobiliaria", max_length=30, blank=True)
    direccion = models.CharField(max_length=200)
    sector = models.CharField("Sector / vereda", max_length=100, blank=True)
    propietario = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, related_name="predios")
    destino = models.CharField(max_length=15, choices=DESTINOS, default="HABITACIONAL")
    estrato = models.PositiveSmallIntegerField(null=True, blank=True)
    area_terreno = models.DecimalField("Área terreno (m²)", max_digits=12, decimal_places=2, default=CERO)
    area_construida = models.DecimalField("Área construida (m²)", max_digits=12, decimal_places=2, default=CERO)
    avaluo = models.DecimalField("Avalúo catastral", max_digits=18, decimal_places=2)
    anio_avaluo = models.PositiveIntegerField("Vigencia del avalúo")
    exento = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["codigo_catastral"]
        verbose_name = "predio"
        verbose_name_plural = "predios"

    def __str__(self):
        return f"{self.codigo_catastral} {self.direccion}"


class Establecimiento(models.Model):
    contribuyente = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, related_name="establecimientos")
    nombre = models.CharField("Nombre comercial", max_length=200)
    matricula = models.CharField("Matrícula / registro de ICA", max_length=40, blank=True)
    direccion = models.CharField(max_length=200)
    actividad = models.CharField("Actividad económica (CIIU)", max_length=10)
    descripcion_actividad = models.CharField(max_length=200, blank=True)
    tarifa_por_mil = models.DecimalField("Tarifa ICA (por mil)", max_digits=6, decimal_places=3)
    avisos = models.BooleanField("Tiene avisos y tableros", default=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "establecimiento de comercio"
        verbose_name_plural = "establecimientos (industria y comercio)"

    def __str__(self):
        return f"{self.nombre} ({self.contribuyente.documento})"


class Liquidacion(models.Model):
    TIPOS = [("PREDIAL", "Impuesto predial"), ("ICA", "Industria y comercio")]
    ESTADOS = [("PENDIENTE", "Pendiente"), ("PARCIAL", "Abono parcial"), ("PAGADA", "Pagada"), ("ANULADA", "Anulada")]
    tipo = models.CharField(max_length=8, choices=TIPOS)
    numero = models.CharField(max_length=30, unique=True, editable=False)
    anio = models.PositiveIntegerField("Vigencia / año gravable")
    predio = models.ForeignKey(Predio, on_delete=models.PROTECT, null=True, blank=True, related_name="liquidaciones")
    establecimiento = models.ForeignKey(Establecimiento, on_delete=models.PROTECT, null=True, blank=True,
                                        related_name="declaraciones")
    tercero = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, related_name="+")
    base = models.DecimalField("Base (avalúo o ingresos netos)", max_digits=18, decimal_places=2)
    ingresos_brutos = models.DecimalField(max_digits=18, decimal_places=2, default=CERO)
    deducciones = models.DecimalField("Devoluciones, exclusiones y exenciones", max_digits=18, decimal_places=2,
                                      default=CERO)
    tarifa_por_mil = models.DecimalField(max_digits=6, decimal_places=3)
    impuesto = models.DecimalField(max_digits=16, decimal_places=2)
    avisos = models.DecimalField("Avisos y tableros", max_digits=16, decimal_places=2, default=CERO)
    sobretasa_ambiental = models.DecimalField(max_digits=16, decimal_places=2, default=CERO)
    sobretasa_bomberil = models.DecimalField(max_digits=16, decimal_places=2, default=CERO)
    retenciones = models.DecimalField("Retenciones y anticipos a descontar", max_digits=16, decimal_places=2,
                                      default=CERO)
    total = models.DecimalField(max_digits=16, decimal_places=2)
    vencimiento = models.DateField()
    estado = models.CharField(max_length=10, choices=ESTADOS, default="PENDIENTE", editable=False)
    comprobante = models.ForeignKey("contabilidad.Comprobante", on_delete=models.SET_NULL, null=True, blank=True,
                                    editable=False, related_name="+")
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-anio", "numero"]
        verbose_name = "liquidación tributaria"
        verbose_name_plural = "liquidaciones y declaraciones"

    def __str__(self):
        return f"{self.numero} {self.get_tipo_display()} {self.anio}"

    @property
    def pagado(self):
        return self.pagos.aggregate(t=Sum("valor"))["t"] or CERO

    @property
    def saldo(self):
        return self.total - self.pagado

    def intereses(self, fecha=None):
        """Intereses moratorios simples diarios sobre el impuesto en mora (art. 634-635 E.T.)."""
        fecha = fecha or timezone.localdate()
        if self.saldo <= 0 or fecha <= self.vencimiento:
            return CERO
        p = ParametrosTributarios.objects.filter(anio=self.anio).first()
        tasa = (p.tasa_mora_anual if p else Decimal("25")) / 100
        dias = (fecha - self.vencimiento).days
        return (self.saldo * tasa / 365 * dias).quantize(Decimal("1"))


class PagoTributo(models.Model):
    liquidacion = models.ForeignKey(Liquidacion, on_delete=models.PROTECT, related_name="pagos")
    fecha = models.DateField(default=timezone.localdate)
    valor = models.DecimalField(max_digits=16, decimal_places=2)
    intereses = models.DecimalField(max_digits=16, decimal_places=2, default=CERO)
    recibo = models.ForeignKey("tesoreria.ReciboCaja", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
