import calendar
import datetime

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from core.utils import MESES


class Periodo(models.Model):
    ABIERTO, FACTURADO, CERRADO = "ABIERTO", "FACTURADO", "CERRADO"
    ESTADOS = [(ABIERTO, "Abierto (lecturas)"), (FACTURADO, "Facturado"), (CERRADO, "Cerrado")]

    anio = models.PositiveSmallIntegerField("Año")
    mes = models.PositiveSmallIntegerField(choices=[(i, MESES[i]) for i in range(1, 13)])
    fecha_inicio = models.DateField("Inicio del periodo de consumo")
    fecha_fin = models.DateField("Fin del periodo de consumo")
    fecha_emision = models.DateField("Fecha de emisión")
    fecha_vencimiento = models.DateField("Pago oportuno hasta")
    fecha_suspension = models.DateField("Fecha de suspensión")
    estado = models.CharField(max_length=10, choices=ESTADOS, default=ABIERTO)

    class Meta:
        ordering = ["-anio", "-mes"]
        unique_together = [("anio", "mes")]
        verbose_name = "periodo de facturación"
        verbose_name_plural = "periodos de facturación"

    def __str__(self):
        return f"{self.anio}-{self.mes:02d}"

    @property
    def nombre(self):
        return f"{MESES[self.mes]} {self.anio}"

    def clave(self):
        return self.anio * 100 + self.mes

    def anteriores(self):
        return Periodo.objects.filter(models.Q(anio__lt=self.anio) | models.Q(anio=self.anio, mes__lt=self.mes))

    @classmethod
    def crear(cls, anio, mes, dias_pago=15):
        inicio = datetime.date(anio, mes, 1)
        fin = datetime.date(anio, mes, calendar.monthrange(anio, mes)[1])
        emision = fin + datetime.timedelta(days=3)
        vence = emision + datetime.timedelta(days=dias_pago)
        obj, _ = cls.objects.get_or_create(anio=anio, mes=mes, defaults=dict(
            fecha_inicio=inicio, fecha_fin=fin, fecha_emision=emision, fecha_vencimiento=vence,
            fecha_suspension=vence + datetime.timedelta(days=5)))
        return obj

    @classmethod
    def abierto(cls):
        return cls.objects.filter(estado=cls.ABIERTO).order_by("anio", "mes").first()


class Lectura(models.Model):
    NOVEDADES = [
        ("NORMAL", "Normal"),
        ("PREDIO_DESOCUPADO", "Predio desocupado"),
        ("FUGA", "Fuga visible"),
        ("SIN_ACCESO", "Sin acceso al medidor"),
        ("MEDIDOR_DANADO", "Medidor dañado / frenado"),
        ("MEDIDOR_ILEGIBLE", "Medidor ilegible / empañado"),
        ("SIN_MEDIDOR", "Sin medidor"),
        ("FRAUDE", "Posible fraude / conexión ilegal"),
    ]
    NOVEDADES_SIN_LECTURA = {"SIN_ACCESO", "MEDIDOR_DANADO", "MEDIDOR_ILEGIBLE", "SIN_MEDIDOR"}
    TIPOS_CONSUMO = [("LEIDO", "Leído"), ("PROMEDIO", "Promedio"), ("ESTIMADO", "Estimado")]

    periodo = models.ForeignKey(Periodo, on_delete=models.PROTECT, related_name="lecturas")
    suscriptor = models.ForeignKey("suscriptores.Suscriptor", on_delete=models.PROTECT, related_name="lecturas")
    medidor = models.ForeignKey("suscriptores.Medidor", on_delete=models.SET_NULL, null=True, blank=True)
    lectura_anterior = models.PositiveIntegerField("Lectura anterior", null=True, blank=True,
                                                   help_text="Vacío = se toma automáticamente.")
    lectura_actual = models.PositiveIntegerField("Lectura actual", null=True, blank=True)
    novedad = models.CharField(max_length=20, choices=NOVEDADES, default="NORMAL")
    consumo = models.IntegerField("Consumo medido (m³)", default=0)
    promedio = models.PositiveIntegerField("Promedio (m³)", default=0)
    consumo_facturado = models.PositiveIntegerField("Consumo a facturar (m³)", default=0)
    tipo_consumo = models.CharField(max_length=10, choices=TIPOS_CONSUMO, default="LEIDO")
    requiere_critica = models.BooleanField("Requiere crítica", default=False)
    critica_revisada = models.BooleanField("Crítica revisada", default=False)
    observacion = models.TextField("Observación", blank=True)
    foto = models.FileField("Foto de evidencia", upload_to="lecturas/%Y/%m/", blank=True)
    latitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    lector = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    fecha_lectura = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-periodo__anio", "-periodo__mes", "suscriptor__ruta", "suscriptor__orden_ruta"]
        unique_together = [("periodo", "suscriptor")]
        verbose_name = "lectura"
        verbose_name_plural = "lecturas"

    def __str__(self):
        return f"{self.periodo} - {self.suscriptor.codigo}"

    def clean(self):
        if self.periodo_id and self.periodo.estado != Periodo.ABIERTO:
            raise ValidationError("El periodo no está abierto para lecturas.")
        if self.novedad not in self.NOVEDADES_SIN_LECTURA and self.lectura_actual is None:
            raise ValidationError({"lectura_actual": "Ingrese la lectura o seleccione una novedad que la impida."})

    def save(self, *args, **kwargs):
        from .services import calcular_lectura
        calcular_lectura(self)
        super().save(*args, **kwargs)
