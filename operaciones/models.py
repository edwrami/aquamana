from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import F
from django.utils import timezone


class OrdenTrabajo(models.Model):
    TIPOS = [
        ("SUSPENSION", "Suspensión por mora"), ("CORTE", "Corte del servicio"), ("RECONEXION", "Reconexión"),
        ("REINSTALACION", "Reinstalación"), ("INSTALACION_ACOMETIDA", "Instalación de acometida"),
        ("INSTALACION_MEDIDOR", "Instalación de medidor"), ("CAMBIO_MEDIDOR", "Cambio de medidor"),
        ("REVISION", "Revisión / verificación de consumo"), ("DANO_ACUEDUCTO", "Reparación daño acueducto"),
        ("DANO_ALCANTARILLADO", "Reparación daño alcantarillado"),
        ("LIMPIEZA_ALCANTARILLADO", "Limpieza / destaponamiento alcantarillado"),
        ("MANTENIMIENTO", "Mantenimiento preventivo de redes"), ("OTRO", "Otro"),
    ]
    PRIORIDADES = [("BAJA", "Baja"), ("MEDIA", "Media"), ("ALTA", "Alta"), ("URGENTE", "Urgente")]
    ESTADOS = [("PENDIENTE", "Pendiente"), ("ASIGNADA", "Asignada"), ("EN_EJECUCION", "En ejecución"),
               ("EJECUTADA", "Ejecutada"), ("CANCELADA", "Cancelada")]
    ABIERTAS = ("PENDIENTE", "ASIGNADA", "EN_EJECUCION")

    numero = models.CharField("Número", max_length=30, unique=True, editable=False)
    tipo = models.CharField(max_length=25, choices=TIPOS)
    prioridad = models.CharField(max_length=10, choices=PRIORIDADES, default="MEDIA")
    estado = models.CharField(max_length=15, choices=ESTADOS, default="PENDIENTE")
    suscriptor = models.ForeignKey("suscriptores.Suscriptor", on_delete=models.PROTECT, null=True, blank=True,
                                   related_name="ordenes")
    direccion = models.CharField("Dirección / ubicación", max_length=200, blank=True)
    descripcion = models.TextField("Descripción")
    pqr = models.ForeignKey("pqr.PQR", on_delete=models.SET_NULL, null=True, blank=True, related_name="ordenes",
                            verbose_name="PQR")
    tecnico = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="ordenes_asignadas", verbose_name="Técnico / cuadrilla")
    fecha_creacion = models.DateTimeField(default=timezone.now)
    fecha_programada = models.DateField("Fecha programada", null=True, blank=True)
    fecha_ejecucion = models.DateTimeField("Fecha de ejecución", null=True, blank=True)
    observaciones_ejecucion = models.TextField("Informe de ejecución", blank=True)
    valor_cobro = models.DecimalField("Valor a cobrar al usuario", max_digits=12, decimal_places=2,
                                      default=Decimal("0"))
    medidor_instalado = models.ForeignKey("suscriptores.Medidor", on_delete=models.SET_NULL, null=True, blank=True,
                                          related_name="+", help_text="Para instalación o cambio de medidor.")
    latitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    creada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+", editable=False)

    class Meta:
        ordering = ["-fecha_creacion"]
        verbose_name = "orden de trabajo"
        verbose_name_plural = "órdenes de trabajo"

    def __str__(self):
        return f"{self.numero} - {self.get_tipo_display()}"

    def save(self, *args, **kwargs):
        from core.models import Consecutivo
        if not self.numero:
            self.numero = Consecutivo.siguiente("ORDEN", "OT", 6)
        if self.suscriptor and not self.direccion:
            self.direccion = self.suscriptor.direccion
        if self.tecnico and self.estado == "PENDIENTE":
            self.estado = "ASIGNADA"
        super().save(*args, **kwargs)

    @property
    def costo_materiales(self):
        return sum((m.cantidad * m.costo_unitario for m in self.materiales.all()), Decimal("0"))


class Material(models.Model):
    UNIDADES = [("UND", "Unidad"), ("M", "Metro"), ("KG", "Kilogramo"), ("L", "Litro"), ("GL", "Galón"),
                ("BULTO", "Bulto"), ("M3", "Metro cúbico")]
    codigo = models.CharField("Código", max_length=30, unique=True)
    nombre = models.CharField(max_length=150)
    unidad = models.CharField(max_length=6, choices=UNIDADES, default="UND")
    stock = models.DecimalField("Existencia", max_digits=12, decimal_places=2, default=Decimal("0"), editable=False)
    stock_minimo = models.DecimalField("Stock mínimo", max_digits=12, decimal_places=2, default=Decimal("0"))
    costo_unitario = models.DecimalField("Costo unitario", max_digits=12, decimal_places=2, default=Decimal("0"))

    class Meta:
        ordering = ["nombre"]
        verbose_name = "material"
        verbose_name_plural = "materiales (inventario)"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

    @property
    def bajo_minimo(self):
        return self.stock <= self.stock_minimo


class MovimientoInventario(models.Model):
    TIPOS = [("ENTRADA", "Entrada (compra / devolución)"), ("SALIDA", "Salida (consumo en obra)"),
             ("AJUSTE_POS", "Ajuste positivo"), ("AJUSTE_NEG", "Ajuste negativo")]
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="movimientos")
    tipo = models.CharField(max_length=12, choices=TIPOS)
    cantidad = models.DecimalField(max_digits=12, decimal_places=2)
    costo_unitario = models.DecimalField("Costo unitario", max_digits=12, decimal_places=2, default=Decimal("0"))
    orden = models.ForeignKey(OrdenTrabajo, on_delete=models.PROTECT, null=True, blank=True,
                              related_name="materiales", verbose_name="Orden de trabajo")
    fecha = models.DateTimeField(default=timezone.now)
    documento = models.CharField("Documento soporte", max_length=60, blank=True)
    observacion = models.CharField(max_length=200, blank=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                editable=False)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "movimiento de inventario"
        verbose_name_plural = "movimientos de inventario"

    def __str__(self):
        return f"{self.get_tipo_display()} {self.cantidad} {self.material}"

    @property
    def signo(self):
        return 1 if self.tipo in ("ENTRADA", "AJUSTE_POS") else -1

    def clean(self):
        if self.cantidad is not None and self.cantidad <= 0:
            raise ValidationError({"cantidad": "La cantidad debe ser positiva."})
        if self.signo < 0 and self.material_id and self.cantidad and self.cantidad > self.material.stock:
            raise ValidationError({"cantidad": f"Existencia insuficiente ({self.material.stock})."})

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Los movimientos de inventario no se modifican; registre un ajuste.")
        if not self.costo_unitario:
            self.costo_unitario = self.material.costo_unitario
        with transaction.atomic():
            super().save(*args, **kwargs)
            Material.objects.filter(pk=self.material_id).update(stock=F("stock") + self.signo * self.cantidad)
            if self.tipo == "ENTRADA" and self.costo_unitario:
                Material.objects.filter(pk=self.material_id).update(costo_unitario=self.costo_unitario)
