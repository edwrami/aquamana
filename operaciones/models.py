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
                ("BULTO", "Bulto"), ("M3", "Metro cúbico"), ("CAJA", "Caja"), ("PAQ", "Paquete"),
                ("RESMA", "Resma"), ("TON", "Tonelada")]
    TIPOS = [("CONSUMO", "Bien de consumo"), ("DEVOLUTIVO", "Bien devolutivo (activo fijo)"),
             ("SERVICIO", "Servicio (no inventariable)")]
    codigo = models.CharField("Código", max_length=30, unique=True)
    nombre = models.CharField(max_length=150)
    unidad = models.CharField(max_length=6, choices=UNIDADES, default="UND")
    tipo_bien = models.CharField("Tipo de bien", max_length=10, choices=TIPOS, default="CONSUMO")
    grupo = models.CharField("Grupo / línea", max_length=60, blank=True)
    stock = models.DecimalField("Existencia total", max_digits=12, decimal_places=2, default=Decimal("0"),
                                editable=False)
    stock_minimo = models.DecimalField("Stock mínimo", max_digits=12, decimal_places=2, default=Decimal("0"))
    stock_maximo = models.DecimalField("Stock máximo", max_digits=12, decimal_places=2, default=Decimal("0"))
    costo_unitario = models.DecimalField("Costo promedio", max_digits=14, decimal_places=4, default=Decimal("0"),
                                         help_text="Se recalcula por promedio ponderado con cada entrada.")
    iva_pct = models.DecimalField("IVA (%)", max_digits=5, decimal_places=2, default=Decimal("0"))
    cuenta_inventario = models.ForeignKey("contabilidad.CuentaContable", on_delete=models.PROTECT, null=True,
                                          blank=True, related_name="+", help_text="Vacío = cuenta INVENTARIO.")
    cuenta_consumo = models.ForeignKey("contabilidad.CuentaContable", on_delete=models.PROTECT, null=True,
                                       blank=True, related_name="+",
                                       help_text="Gasto o costo al consumir. Vacío = COSTO_MATERIALES.")
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "elemento de almacén"
        verbose_name_plural = "elementos de almacén"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

    @property
    def bajo_minimo(self):
        return self.stock <= self.stock_minimo

    @property
    def valor_inventario(self):
        return (self.stock * self.costo_unitario).quantize(Decimal("0.01"))


class MovimientoInventario(models.Model):
    """Kardex: cada fila es una entrada o salida valorizada al costo promedio ponderado."""

    TIPOS = [("ENTRADA", "Entrada"), ("SALIDA", "Salida"),
             ("AJUSTE_POS", "Ajuste positivo / sobrante"), ("AJUSTE_NEG", "Ajuste negativo / faltante")]
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="movimientos")
    bodega = models.ForeignKey("almacen.Bodega", on_delete=models.PROTECT, null=True, blank=True,
                               related_name="movimientos")
    tipo = models.CharField(max_length=12, choices=TIPOS)
    cantidad = models.DecimalField(max_digits=12, decimal_places=2)
    costo_unitario = models.DecimalField("Costo unitario", max_digits=14, decimal_places=4, default=Decimal("0"))
    orden = models.ForeignKey(OrdenTrabajo, on_delete=models.PROTECT, null=True, blank=True,
                              related_name="materiales", verbose_name="Orden de trabajo")
    documento_almacen = models.ForeignKey("almacen.DocumentoAlmacen", on_delete=models.PROTECT, null=True,
                                          blank=True, related_name="movimientos", editable=False)
    fecha = models.DateTimeField(default=timezone.now)
    documento = models.CharField("Documento soporte", max_length=60, blank=True)
    observacion = models.CharField(max_length=200, blank=True)
    saldo_cantidad = models.DecimalField("Saldo cantidad", max_digits=12, decimal_places=2, default=Decimal("0"),
                                         editable=False)
    saldo_costo = models.DecimalField("Costo promedio después", max_digits=14, decimal_places=4,
                                      default=Decimal("0"), editable=False)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                editable=False)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "movimiento de kardex"
        verbose_name_plural = "kardex (movimientos de inventario)"

    def __str__(self):
        return f"{self.get_tipo_display()} {self.cantidad} {self.material}"

    @property
    def signo(self):
        return 1 if self.tipo in ("ENTRADA", "AJUSTE_POS") else -1

    @property
    def valor(self):
        return (self.cantidad * self.costo_unitario).quantize(Decimal("0.01"))

    def _bodega(self):
        from almacen.models import Bodega
        return self.bodega or Bodega.principal()

    def clean(self):
        if self.cantidad is not None and self.cantidad <= 0:
            raise ValidationError({"cantidad": "La cantidad debe ser positiva."})
        if self.signo < 0 and self.material_id and self.cantidad:
            from almacen.models import Existencia
            disp = Existencia.cantidad_en(self.material, self._bodega())
            if self.cantidad > disp:
                raise ValidationError({"cantidad": f"Existencia insuficiente en {self._bodega()} ({disp})."})

    def save(self, *args, **kwargs):
        from almacen.models import Existencia

        if self.pk:
            raise ValidationError("Los movimientos de kardex no se modifican; registre un ajuste.")
        with transaction.atomic():
            mat = Material.objects.select_for_update().get(pk=self.material_id)
            self.bodega = self._bodega()
            ex = Existencia.objects.select_for_update().get_or_create(material=mat, bodega=self.bodega)[0]
            if self.signo > 0:
                if not self.costo_unitario:
                    self.costo_unitario = mat.costo_unitario
                total = mat.stock + self.cantidad
                if total > 0:
                    mat.costo_unitario = ((mat.stock * mat.costo_unitario + self.cantidad * self.costo_unitario)
                                          / total).quantize(Decimal("0.0001"))
                mat.stock = total
                ex.cantidad += self.cantidad
            else:
                if self.cantidad > ex.cantidad:
                    raise ValidationError(f"Existencia insuficiente de {mat} en {self.bodega} ({ex.cantidad}).")
                self.costo_unitario = mat.costo_unitario
                mat.stock -= self.cantidad
                ex.cantidad -= self.cantidad
            self.saldo_cantidad, self.saldo_costo = mat.stock, mat.costo_unitario
            super().save(*args, **kwargs)
            Material.objects.filter(pk=mat.pk).update(stock=mat.stock, costo_unitario=mat.costo_unitario)
            ex.save(update_fields=["cantidad"])
