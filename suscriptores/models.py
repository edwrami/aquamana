from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum
from django.utils import timezone

from core.choices import ESTRATOS, RESIDENCIAL, TIPOS_DOCUMENTO, USOS


class Barrio(models.Model):
    ZONAS = [("URBANA", "Urbana"), ("RURAL", "Rural")]
    nombre = models.CharField(max_length=100, unique=True)
    sector = models.CharField(max_length=100, blank=True)
    zona = models.CharField(max_length=10, choices=ZONAS, default="URBANA")

    class Meta:
        ordering = ["nombre"]
        verbose_name = "barrio / vereda"
        verbose_name_plural = "barrios / veredas"

    def __str__(self):
        return self.nombre


class Ruta(models.Model):
    codigo = models.CharField("Código", max_length=20, unique=True)
    nombre = models.CharField(max_length=100)
    ciclo = models.PositiveSmallIntegerField("Ciclo de facturación", default=1)
    lector = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="rutas_asignadas")

    class Meta:
        ordering = ["codigo"]
        verbose_name = "ruta de lectura"
        verbose_name_plural = "rutas de lectura"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"


class Suscriptor(models.Model):
    ACTIVO, SUSPENDIDO, CORTADO, RETIRADO = "ACTIVO", "SUSPENDIDO", "CORTADO", "RETIRADO"
    ESTADOS = [(ACTIVO, "Activo"), (SUSPENDIDO, "Suspendido"), (CORTADO, "Cortado"), (RETIRADO, "Retirado")]
    ESTADOS_FACTURABLES = (ACTIVO, SUSPENDIDO)

    codigo = models.CharField("Código / cuenta", max_length=20, unique=True, blank=True,
                              help_text="Si lo deja vacío se asigna automáticamente.")
    tipo_documento = models.CharField("Tipo de documento", max_length=5, choices=TIPOS_DOCUMENTO, default="CC")
    numero_documento = models.CharField("Número de documento", max_length=30)
    nombre = models.CharField("Nombre del suscriptor", max_length=200)
    telefono = models.CharField("Teléfono", max_length=50, blank=True)
    email = models.EmailField("Correo", blank=True)
    direccion = models.CharField("Dirección del predio", max_length=200)
    barrio = models.ForeignKey(Barrio, on_delete=models.PROTECT, related_name="suscriptores")
    ruta = models.ForeignKey(Ruta, on_delete=models.PROTECT, related_name="suscriptores")
    orden_ruta = models.PositiveIntegerField("Orden en la ruta", default=0)
    uso = models.CharField(max_length=15, choices=USOS, default=RESIDENCIAL)
    estrato = models.PositiveSmallIntegerField(choices=ESTRATOS, null=True, blank=True,
                                               help_text="Obligatorio para uso residencial.")
    servicio_acueducto = models.BooleanField("Acueducto", default=True)
    servicio_alcantarillado = models.BooleanField("Alcantarillado", default=True)
    servicio_aseo = models.BooleanField("Aseo", default=False)
    estado = models.CharField(max_length=12, choices=ESTADOS, default=ACTIVO)
    saldo_favor = models.DecimalField("Saldo a favor", max_digits=14, decimal_places=2, default=Decimal("0"))
    fecha_vinculacion = models.DateField("Fecha de vinculación", default=timezone.localdate)
    latitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    observaciones = models.TextField(blank=True)

    class Meta:
        ordering = ["codigo"]
        verbose_name = "suscriptor"
        verbose_name_plural = "suscriptores"
        indexes = [models.Index(fields=["numero_documento"]), models.Index(fields=["nombre"])]

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

    def clean(self):
        if self.uso == RESIDENCIAL and not self.estrato:
            raise ValidationError({"estrato": "El uso residencial requiere estrato."})
        if not (self.servicio_acueducto or self.servicio_alcantarillado or self.servicio_aseo):
            raise ValidationError("El suscriptor debe tener al menos un servicio.")

    def save(self, *args, **kwargs):
        if not self.codigo:
            ultimo = Suscriptor.objects.filter(codigo__regex=r"^\d+$").order_by("-codigo").first()
            siguiente = int(ultimo.codigo) + 1 if ultimo else 1
            self.codigo = f"{siguiente:06d}"
        if self.uso != RESIDENCIAL:
            self.estrato = None
        super().save(*args, **kwargs)

    @property
    def clase_uso(self):
        return f"Estrato {self.estrato}" if self.uso == RESIDENCIAL else self.get_uso_display()

    @property
    def medidor_activo(self):
        return self.medidores.filter(estado=Medidor.INSTALADO).order_by("-fecha_instalacion").first()

    def facturas_pendientes(self):
        return self.facturas.filter(estado__in=["PENDIENTE", "PARCIAL"], saldo__gt=0)

    def facturas_vencidas(self, fecha=None):
        fecha = fecha or timezone.localdate()
        return self.facturas_pendientes().filter(fecha_vencimiento__lt=fecha)

    @property
    def deuda_total(self):
        return self.facturas_pendientes().aggregate(t=Sum("saldo"))["t"] or Decimal("0")

    @property
    def deuda_vencida(self):
        return self.facturas_vencidas().aggregate(t=Sum("saldo"))["t"] or Decimal("0")


class Medidor(models.Model):
    BODEGA, INSTALADO, RETIRADO, DANADO = "BODEGA", "INSTALADO", "RETIRADO", "DANADO"
    ESTADOS = [(BODEGA, "En bodega"), (INSTALADO, "Instalado"), (RETIRADO, "Retirado"), (DANADO, "Dañado")]
    DIAMETROS = [("1/2", '1/2"'), ("3/4", '3/4"'), ("1", '1"'), ("1 1/2", '1 1/2"'), ("2", '2"'), ("3", '3"')]
    TIPOS = [("VOLUMETRICO", "Volumétrico"), ("VELOCIDAD", "Velocidad / chorro único"),
             ("MULTICHORRO", "Multichorro"), ("ULTRASONICO", "Ultrasónico / inteligente")]

    serial = models.CharField(max_length=50, unique=True)
    marca = models.CharField(max_length=60, blank=True)
    tipo = models.CharField(max_length=15, choices=TIPOS, default="VOLUMETRICO")
    diametro = models.CharField("Diámetro", max_length=6, choices=DIAMETROS, default="1/2")
    suscriptor = models.ForeignKey(Suscriptor, on_delete=models.PROTECT, null=True, blank=True,
                                   related_name="medidores")
    estado = models.CharField(max_length=10, choices=ESTADOS, default=BODEGA)
    lectura_inicial = models.PositiveIntegerField("Lectura inicial (m³)", default=0)
    fecha_instalacion = models.DateField("Fecha de instalación", null=True, blank=True)
    fecha_retiro = models.DateField("Fecha de retiro", null=True, blank=True)
    fecha_calibracion = models.DateField("Última calibración", null=True, blank=True)

    class Meta:
        ordering = ["serial"]
        verbose_name = "medidor"
        verbose_name_plural = "medidores"

    def __str__(self):
        return f"{self.serial} ({self.marca})" if self.marca else self.serial

    def clean(self):
        if self.estado == self.INSTALADO and not self.suscriptor:
            raise ValidationError({"suscriptor": "Un medidor instalado debe tener suscriptor."})
