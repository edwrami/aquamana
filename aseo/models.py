"""Servicio público de aseo (metodología tarifaria CRA: Res. 720 de 2015 y sus modificaciones; Res. 853 de 2018
para municipios de hasta 5.000 suscriptores). La empresa calcula sus costos de referencia en su estudio tarifario y
los registra aquí; el sistema liquida cada suscriptor:

  Tarifa = [ CFT + CVNA × (TRBL + TRLU + TRNA + TRRA) + VBA × TA ] × (1 ± factor de subsidio/contribución)
  CFT    = CCS + CLUS + CBLS           (cargo fijo por suscriptor)
  CVNA   = CRT + CDF + CTL             (costo variable por tonelada no aprovechable)
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from core.choices import ESTRATOS, RESIDENCIAL, USOS

CERO = Decimal("0")


class PrestadorAseo(models.Model):
    """Quién presta el servicio. Si es un tercero, la empresa solo factura y recauda por cuenta de él."""

    nombre = models.CharField(max_length=150)
    propio = models.BooleanField("Lo presta la misma empresa", default=True)
    tercero = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, null=True, blank=True,
                                help_text="Empresa de aseo (facturación conjunta).")
    convenio = models.CharField("Convenio de facturación conjunta", max_length=120, blank=True)
    comision_pct = models.DecimalField("Comisión por facturación y recaudo (%)", max_digits=5, decimal_places=2,
                                       default=CERO)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "prestador de aseo"
        verbose_name_plural = "prestadores de aseo"

    def __str__(self):
        return self.nombre

    def clean(self):
        if not self.propio and not self.tercero:
            raise ValidationError({"tercero": "Indique el tercero que presta el servicio."})


class TarifaAseo(models.Model):
    prestador = models.ForeignKey(PrestadorAseo, on_delete=models.PROTECT, related_name="tarifas")
    nombre = models.CharField(max_length=100)
    uso = models.CharField(max_length=15, choices=USOS, default=RESIDENCIAL)
    estrato = models.PositiveSmallIntegerField(choices=ESTRATOS, null=True, blank=True)
    vigente_desde = models.DateField(default=timezone.localdate)
    activa = models.BooleanField(default=True)
    # Cargo fijo ($/suscriptor-mes)
    ccs = models.DecimalField("CCS comercialización", max_digits=12, decimal_places=2, default=CERO)
    clus = models.DecimalField("CLUS limpieza urbana", max_digits=12, decimal_places=2, default=CERO,
                               help_text="Corte de césped, poda, lavado, cestas, playas.")
    cbls = models.DecimalField("CBLS barrido y limpieza", max_digits=12, decimal_places=2, default=CERO)
    # Cargo variable ($/tonelada)
    crt = models.DecimalField("CRT recolección y transporte ($/t)", max_digits=12, decimal_places=2, default=CERO)
    cdf = models.DecimalField("CDF disposición final ($/t)", max_digits=12, decimal_places=2, default=CERO)
    ctl = models.DecimalField("CTL tratamiento de lixiviados ($/t)", max_digits=12, decimal_places=2, default=CERO)
    vba = models.DecimalField("VBA aprovechamiento ($/t)", max_digits=12, decimal_places=2, default=CERO)
    # Toneladas por suscriptor-mes (promedio del área de prestación)
    trbl = models.DecimalField("TRBL t barrido/limpieza", max_digits=10, decimal_places=6, default=CERO)
    trlu = models.DecimalField("TRLU t limpieza urbana", max_digits=10, decimal_places=6, default=CERO)
    trna = models.DecimalField("TRNA t no aprovechables", max_digits=10, decimal_places=6, default=CERO)
    trra = models.DecimalField("TRRA t rechazo aprovechamiento", max_digits=10, decimal_places=6, default=CERO)
    ta = models.DecimalField("TA t aprovechables", max_digits=10, decimal_places=6, default=CERO)
    porcentaje = models.DecimalField("Subsidio (-) / contribución (+) %", max_digits=6, decimal_places=2,
                                     default=CERO)
    acto = models.CharField("Acto de aprobación / estudio de costos", max_length=150, blank=True)

    class Meta:
        ordering = ["uso", "estrato", "-vigente_desde"]
        verbose_name = "tarifa de aseo"
        verbose_name_plural = "tarifas de aseo"

    def __str__(self):
        return f"{self.nombre} ({self.vigente_desde:%d/%m/%Y})"

    def clean(self):
        if self.uso == RESIDENCIAL and not self.estrato:
            raise ValidationError({"estrato": "La tarifa residencial requiere estrato."})
        if self.uso != RESIDENCIAL:
            self.estrato = None

    @property
    def cft(self):
        return self.ccs + self.clus + self.cbls

    @property
    def cvna(self):
        return self.crt + self.cdf + self.ctl

    @classmethod
    def para(cls, uso, estrato, fecha=None):
        fecha = fecha or timezone.localdate()
        qs = cls.objects.filter(activa=True, uso=uso, vigente_desde__lte=fecha, prestador__activo=True)
        qs = qs.filter(estrato=estrato) if uso == RESIDENCIAL else qs.filter(estrato__isnull=True)
        return qs.select_related("prestador").order_by("-vigente_desde").first()


class Aforo(models.Model):
    """Grandes productores aforados y multiusuarios: reemplaza las toneladas promedio del suscriptor."""

    TIPOS = [("AFORO", "Aforo (gran productor)"), ("MULTIUSUARIO", "Multiusuario"),
             ("DESOCUPADO", "Predio desocupado")]
    suscriptor = models.ForeignKey("suscriptores.Suscriptor", on_delete=models.CASCADE, related_name="aforos_aseo")
    tipo = models.CharField(max_length=15, choices=TIPOS, default="AFORO")
    fecha = models.DateField(default=timezone.localdate)
    toneladas_mes = models.DecimalField("Toneladas no aprovechables por mes (aforo)", max_digits=10,
                                        decimal_places=4, default=CERO)
    toneladas_aprovechables = models.DecimalField(max_digits=10, decimal_places=4, default=CERO)
    unidades = models.PositiveIntegerField("Unidades (multiusuario)", default=1)
    acta = models.CharField("Acta de aforo", max_length=60, blank=True)
    vigente = models.BooleanField(default=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "aforo / multiusuario"
        verbose_name_plural = "aforos y multiusuarios de aseo"

    def __str__(self):
        return f"{self.get_tipo_display()} {self.suscriptor.codigo}"
