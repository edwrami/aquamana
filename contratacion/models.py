"""Contratación: plan anual de adquisiciones, contratos con su CDP/RP, garantías, actas y novedades. Las empresas
de servicios públicos oficiales contratan con régimen privado y su manual de contratación (Ley 142 de 1994, art.
31); las demás entidades públicas con la Ley 80 de 1993 y la Ley 1150 de 2007. Publicación en SECOP según aplique."""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Sum
from django.utils import timezone

from core.models import Consecutivo

CERO = Decimal("0")
MODALIDADES = [("DIRECTA", "Contratación directa"), ("MINIMA", "Mínima cuantía"), ("ABREVIADA", "Selección abreviada"),
               ("LICITACION", "Licitación pública"), ("MERITOS", "Concurso de méritos"),
               ("REGIMEN_ESPECIAL", "Régimen especial / manual de contratación (ESP)")]


class ItemPAA(models.Model):
    anio = models.PositiveIntegerField("Vigencia")
    codigo_unspsc = models.CharField("Código UNSPSC", max_length=40, blank=True)
    descripcion = models.CharField(max_length=255)
    fecha_estimada = models.DateField("Fecha estimada de inicio del proceso")
    duracion_meses = models.PositiveSmallIntegerField(default=1)
    modalidad = models.CharField(max_length=20, choices=MODALIDADES, default="REGIMEN_ESPECIAL")
    valor = models.DecimalField("Valor estimado", max_digits=18, decimal_places=2)
    fuente = models.CharField(max_length=100, default="Recursos propios")
    dependencia = models.ForeignKey("core.Dependencia", on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ["anio", "fecha_estimada"]
        verbose_name = "ítem del plan anual de adquisiciones"
        verbose_name_plural = "plan anual de adquisiciones"

    def __str__(self):
        return f"{self.anio} {self.descripcion}"


class Contrato(models.Model):
    TIPOS = [("SERVICIOS", "Prestación de servicios"), ("SUMINISTRO", "Suministro"), ("OBRA", "Obra"),
             ("COMPRAVENTA", "Compraventa"), ("CONSULTORIA", "Consultoría"), ("INTERVENTORIA", "Interventoría"),
             ("ARRENDAMIENTO", "Arrendamiento"), ("CONVENIO", "Convenio"), ("OTRO", "Otro")]
    ESTADOS = [("ELABORACION", "En elaboración"), ("SUSCRITO", "Suscrito"), ("EJECUCION", "En ejecución"),
               ("SUSPENDIDO", "Suspendido"), ("TERMINADO", "Terminado"), ("LIQUIDADO", "Liquidado")]
    numero = models.CharField(max_length=30, unique=True, editable=False)
    anio = models.PositiveIntegerField("Vigencia", default=2026)
    modalidad = models.CharField(max_length=20, choices=MODALIDADES, default="REGIMEN_ESPECIAL")
    tipo = models.CharField(max_length=15, choices=TIPOS, default="SERVICIOS")
    objeto = models.TextField()
    contratista = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, related_name="contratos")
    valor = models.DecimalField("Valor inicial", max_digits=18, decimal_places=2)
    plazo_dias = models.PositiveIntegerField("Plazo (días)")
    fecha_firma = models.DateField(null=True, blank=True)
    fecha_inicio = models.DateField(null=True, blank=True)
    fecha_terminacion = models.DateField(null=True, blank=True)
    dependencia = models.ForeignKey("core.Dependencia", on_delete=models.SET_NULL, null=True, blank=True)
    supervisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="contratos_supervisados")
    item_paa = models.ForeignKey(ItemPAA, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Ítem del PAA")
    cdp = models.ForeignKey("presupuesto.CDP", on_delete=models.PROTECT, null=True, blank=True, related_name="contratos")
    registro_presupuestal = models.ForeignKey("presupuesto.RegistroPresupuestal", on_delete=models.PROTECT, null=True,
                                              blank=True, related_name="contratos")
    numero_proceso = models.CharField("Número de proceso / SECOP", max_length=60, blank=True)
    url_secop = models.URLField("Enlace SECOP", blank=True)
    expediente = models.ForeignKey("documental.Expediente", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    estado = models.CharField(max_length=12, choices=ESTADOS, default="ELABORACION")

    class Meta:
        ordering = ["-anio", "-numero"]
        verbose_name = "contrato"
        verbose_name_plural = "contratos"

    def __str__(self):
        return f"{self.numero} {self.contratista.nombre}"

    def save(self, *a, **k):
        if not self.numero:
            self.numero = Consecutivo.siguiente(f"CONTRATO_{self.anio}", f"C{self.anio}-", 4)
        super().save(*a, **k)

    @property
    def adiciones(self):
        return self.actas.filter(tipo="ADICION").aggregate(t=Sum("valor"))["t"] or CERO

    @property
    def valor_total(self):
        return self.valor + self.adiciones

    @property
    def pagado(self):
        if not self.registro_presupuestal_id:
            return CERO
        return sum((c.pagado for c in self.registro_presupuestal.cuentas_por_pagar.exclude(estado="ANULADA")), CERO)

    @property
    def avance_financiero(self):
        return (self.pagado * 100 / self.valor_total).quantize(Decimal("0.1")) if self.valor_total else CERO


class Garantia(models.Model):
    AMPAROS = [("CUMPLIMIENTO", "Cumplimiento"), ("CALIDAD", "Calidad del servicio / bienes"),
               ("SALARIOS", "Salarios y prestaciones"), ("ESTABILIDAD", "Estabilidad de la obra"),
               ("ANTICIPO", "Buen manejo del anticipo"), ("RCE", "Responsabilidad civil extracontractual")]
    contrato = models.ForeignKey(Contrato, on_delete=models.CASCADE, related_name="garantias")
    amparo = models.CharField(max_length=15, choices=AMPAROS)
    aseguradora = models.CharField(max_length=120)
    poliza = models.CharField("Número de póliza", max_length=60)
    valor = models.DecimalField(max_digits=18, decimal_places=2)
    vigente_desde = models.DateField()
    vigente_hasta = models.DateField()
    aprobada = models.BooleanField(default=False)

    class Meta:
        verbose_name = "garantía"
        verbose_name_plural = "garantías"


class Acta(models.Model):
    TIPOS = [("INICIO", "Acta de inicio"), ("ADICION", "Adición en valor"), ("PRORROGA", "Prórroga"),
             ("SUSPENSION", "Suspensión"), ("REINICIO", "Reinicio"), ("CESION", "Cesión"),
             ("INFORME", "Informe de supervisión"), ("TERMINACION", "Terminación"), ("LIQUIDACION", "Liquidación")]
    contrato = models.ForeignKey(Contrato, on_delete=models.CASCADE, related_name="actas")
    tipo = models.CharField(max_length=12, choices=TIPOS)
    fecha = models.DateField(default=timezone.localdate)
    valor = models.DecimalField(max_digits=18, decimal_places=2, default=CERO)
    dias = models.IntegerField(default=0)
    descripcion = models.TextField(blank=True)
    archivo = models.FileField(upload_to="contratacion/%Y/", blank=True)

    class Meta:
        ordering = ["fecha", "id"]
        verbose_name = "acta / novedad contractual"
        verbose_name_plural = "actas y novedades contractuales"

    def save(self, *a, **k):
        super().save(*a, **k)
        c = self.contrato
        if self.tipo == "INICIO":
            c.fecha_inicio, c.estado = self.fecha, "EJECUCION"
            import datetime
            c.fecha_terminacion = self.fecha + datetime.timedelta(days=c.plazo_dias)
        elif self.tipo == "PRORROGA" and c.fecha_terminacion:
            import datetime
            c.fecha_terminacion = c.fecha_terminacion + datetime.timedelta(days=self.dias)
        elif self.tipo in ("SUSPENSION", "REINICIO", "TERMINACION", "LIQUIDACION"):
            c.estado = {"SUSPENSION": "SUSPENDIDO", "REINICIO": "EJECUCION", "TERMINACION": "TERMINADO",
                        "LIQUIDACION": "LIQUIDADO"}[self.tipo]
        c.save()
