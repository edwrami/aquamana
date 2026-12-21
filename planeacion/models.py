"""Planeación: plan de desarrollo municipal o plan estratégico / de acción de la empresa (Ley 152 de 1994),
metas de producto y resultado, proyectos (BPIN) articulados con los rubros presupuestales y su seguimiento."""
from decimal import Decimal

from django.db import models
from django.db.models import Sum

CERO = Decimal("0")


class Plan(models.Model):
    TIPOS = [("PDM", "Plan de desarrollo municipal"), ("ESTRATEGICO", "Plan estratégico de la empresa"),
             ("ACCION", "Plan de acción anual"), ("PGIRS", "PGIRS (residuos sólidos)"),
             ("PUEAA", "Programa de uso eficiente y ahorro del agua")]
    tipo = models.CharField(max_length=12, choices=TIPOS, default="ESTRATEGICO")
    nombre = models.CharField(max_length=200)
    anio_inicio = models.PositiveIntegerField()
    anio_fin = models.PositiveIntegerField()
    acto = models.CharField("Acto de adopción", max_length=150, blank=True)
    vigente = models.BooleanField(default=True)

    class Meta:
        ordering = ["-anio_inicio"]
        verbose_name = "plan"
        verbose_name_plural = "planes"

    def __str__(self):
        return f"{self.nombre} {self.anio_inicio}-{self.anio_fin}"


class Componente(models.Model):
    NIVELES = [("EJE", "Eje / línea estratégica"), ("SECTOR", "Sector"), ("PROGRAMA", "Programa"),
               ("SUBPROGRAMA", "Subprograma")]
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="componentes")
    padre = models.ForeignKey("self", on_delete=models.CASCADE, null=True, blank=True, related_name="hijos")
    nivel = models.CharField(max_length=12, choices=NIVELES)
    codigo = models.CharField(max_length=30)
    nombre = models.CharField(max_length=255)

    class Meta:
        ordering = ["plan", "codigo"]
        verbose_name = "componente del plan"
        verbose_name_plural = "componentes del plan (ejes, programas)"

    def __str__(self):
        return f"{self.codigo} {self.nombre}"


class Meta(models.Model):
    TIPOS = [("PRODUCTO", "Meta de producto"), ("RESULTADO", "Meta de resultado")]
    componente = models.ForeignKey(Componente, on_delete=models.CASCADE, related_name="metas")
    codigo = models.CharField(max_length=30)
    tipo = models.CharField(max_length=10, choices=TIPOS, default="PRODUCTO")
    descripcion = models.TextField()
    indicador = models.CharField(max_length=255)
    unidad = models.CharField(max_length=50, default="Número")
    linea_base = models.DecimalField(max_digits=14, decimal_places=2, default=CERO)
    meta = models.DecimalField("Meta del periodo", max_digits=14, decimal_places=2)
    dependencia = models.ForeignKey("core.Dependencia", on_delete=models.SET_NULL, null=True, blank=True,
                                    verbose_name="Responsable")

    class Meta:
        ordering = ["componente__codigo", "codigo"]
        verbose_name = "meta"
        verbose_name_plural = "metas"

    def __str__(self):
        return f"{self.codigo} {self.indicador}"

    @property
    def ejecutado(self):
        return self.avances.aggregate(t=Sum("ejecutado"))["t"] or CERO

    @property
    def avance_pct(self):
        return (self.ejecutado * 100 / self.meta).quantize(Decimal("0.1")) if self.meta else CERO


class AvanceMeta(models.Model):
    meta = models.ForeignKey(Meta, on_delete=models.CASCADE, related_name="avances")
    anio = models.PositiveIntegerField()
    programado = models.DecimalField(max_digits=14, decimal_places=2, default=CERO)
    ejecutado = models.DecimalField(max_digits=14, decimal_places=2, default=CERO)
    evidencia = models.TextField(blank=True)
    archivo = models.FileField(upload_to="planeacion/%Y/", blank=True)

    class Meta:
        unique_together = [("meta", "anio")]
        ordering = ["meta", "anio"]
        verbose_name = "avance anual de meta"
        verbose_name_plural = "avances de metas"


class Proyecto(models.Model):
    ESTADOS = [("FORMULADO", "Formulado"), ("VIABILIZADO", "Viabilizado / registrado"),
               ("EJECUCION", "En ejecución"), ("TERMINADO", "Terminado"), ("SUSPENDIDO", "Suspendido")]
    codigo = models.CharField("Código BPIN / interno", max_length=40, unique=True)
    nombre = models.CharField(max_length=255)
    metas = models.ManyToManyField(Meta, related_name="proyectos", blank=True)
    dependencia = models.ForeignKey("core.Dependencia", on_delete=models.SET_NULL, null=True, blank=True)
    valor_total = models.DecimalField(max_digits=18, decimal_places=2, default=CERO)
    rubros = models.ManyToManyField("presupuesto.Rubro", related_name="proyectos", blank=True)
    fecha_inicio = models.DateField(null=True, blank=True)
    fecha_fin = models.DateField(null=True, blank=True)
    estado = models.CharField(max_length=12, choices=ESTADOS, default="FORMULADO")
    avance_fisico = models.DecimalField("Avance físico (%)", max_digits=5, decimal_places=2, default=CERO)

    class Meta:
        ordering = ["codigo"]
        verbose_name = "proyecto"
        verbose_name_plural = "proyectos (banco de proyectos)"

    def __str__(self):
        return f"{self.codigo} {self.nombre}"

    @property
    def apropiado(self):
        return sum((r.definitiva for r in self.rubros.filter(acepta_movimiento=True)), CERO)

    @property
    def comprometido(self):
        return sum((r.compromisos for r in self.rubros.filter(acepta_movimiento=True)), CERO)

    @property
    def pagado(self):
        return sum((r.pagos for r in self.rubros.filter(acepta_movimiento=True)), CERO)
