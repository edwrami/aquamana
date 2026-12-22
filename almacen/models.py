"""Almacén: bodegas, documentos de entrada/salida, toma física, activos fijos y depreciación."""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

CERO = Decimal("0")


class Bodega(models.Model):
    codigo = models.CharField("Código", max_length=20, unique=True)
    nombre = models.CharField(max_length=100)
    ubicacion = models.CharField("Ubicación", max_length=200, blank=True)
    responsable = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["codigo"]
        verbose_name = "bodega"
        verbose_name_plural = "bodegas"

    def __str__(self):
        return self.nombre

    @classmethod
    def principal(cls):
        return cls.objects.get_or_create(codigo="PRINCIPAL", defaults={"nombre": "Almacén principal"})[0]


class Existencia(models.Model):
    material = models.ForeignKey("operaciones.Material", on_delete=models.CASCADE, related_name="existencias")
    bodega = models.ForeignKey(Bodega, on_delete=models.PROTECT, related_name="existencias")
    cantidad = models.DecimalField(max_digits=12, decimal_places=2, default=CERO)

    class Meta:
        unique_together = [("material", "bodega")]
        verbose_name = "existencia por bodega"
        verbose_name_plural = "existencias por bodega"

    def __str__(self):
        return f"{self.material} en {self.bodega}: {self.cantidad}"

    @classmethod
    def cantidad_en(cls, material, bodega):
        e = cls.objects.filter(material=material, bodega=bodega).first()
        return e.cantidad if e else CERO


class DocumentoAlmacen(models.Model):
    TIPOS = [
        ("ENTRADA_COMPRA", "Entrada por compra"),
        ("ENTRADA_DONACION", "Entrada por donación / sobrante / sin costo para el proveedor"),
        ("DEVOLUCION", "Devolución de dependencia al almacén"),
        ("SALIDA_CONSUMO", "Salida a dependencia (consumo)"),
        ("SALIDA_ORDEN", "Salida a orden de trabajo"),
        ("TRASLADO", "Traslado entre bodegas"),
        ("BAJA", "Baja de elementos (daño, obsolescencia, pérdida)"),
        ("AJUSTE_POS", "Ajuste positivo (toma física)"),
        ("AJUSTE_NEG", "Ajuste negativo (toma física)"),
    ]
    ENTRADAS = ("ENTRADA_COMPRA", "ENTRADA_DONACION", "DEVOLUCION", "AJUSTE_POS")
    PREFIJOS = {"ENTRADA_COMPRA": "EA", "ENTRADA_DONACION": "ED", "DEVOLUCION": "DV", "SALIDA_CONSUMO": "SA",
                "SALIDA_ORDEN": "SO", "TRASLADO": "TR", "BAJA": "BJ", "AJUSTE_POS": "AP", "AJUSTE_NEG": "AN"}
    ESTADOS = [("BORRADOR", "Borrador"), ("APROBADO", "Aprobado"), ("ANULADO", "Anulado")]

    tipo = models.CharField(max_length=16, choices=TIPOS)
    numero = models.CharField("Número", max_length=30, blank=True, editable=False)
    fecha = models.DateField(default=timezone.localdate)
    bodega = models.ForeignKey(Bodega, on_delete=models.PROTECT, related_name="documentos")
    bodega_destino = models.ForeignKey(Bodega, on_delete=models.PROTECT, null=True, blank=True,
                                       related_name="documentos_destino", help_text="Solo para traslados.")
    tercero = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, null=True, blank=True,
                                verbose_name="Proveedor / tercero")
    factura_proveedor = models.CharField("Factura o documento del proveedor", max_length=60, blank=True)
    contrato = models.CharField("Contrato / orden de compra", max_length=60, blank=True)
    vencimiento_pago = models.DateField("Vencimiento del pago", null=True, blank=True)
    orden_compra = models.ForeignKey("OrdenCompra", on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="entradas", editable=False)
    conceptos_retencion = models.ManyToManyField("tesoreria.ConceptoRetencion", blank=True,
                                                 verbose_name="Retenciones (entrada por compra)")
    registro_presupuestal = models.ForeignKey("presupuesto.RegistroPresupuestal", on_delete=models.PROTECT,
                                              null=True, blank=True, related_name="+",
                                              verbose_name="Registro presupuestal (RP)")
    dependencia = models.CharField("Dependencia que recibe o entrega", max_length=100, blank=True)
    recibe = models.CharField("Funcionario que recibe / entrega", max_length=150, blank=True)
    orden = models.ForeignKey("operaciones.OrdenTrabajo", on_delete=models.PROTECT, null=True, blank=True,
                              verbose_name="Orden de trabajo")
    cuenta_contrapartida = models.ForeignKey("contabilidad.CuentaContable", on_delete=models.PROTECT, null=True,
                                             blank=True, related_name="+",
                                             help_text="Opcional: cuenta de gasto o costo distinta a la del elemento.")
    observacion = models.TextField("Observaciones", blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="BORRADOR")
    comprobante = models.ForeignKey("contabilidad.Comprobante", on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+", editable=False)
    cuenta_por_pagar = models.ForeignKey("tesoreria.CuentaPorPagar", on_delete=models.SET_NULL, null=True,
                                         blank=True, related_name="documentos_almacen", editable=False)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   editable=False, related_name="+")
    aprobado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     editable=False, related_name="+")
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "documento de almacén"
        verbose_name_plural = "documentos de almacén"

    def __str__(self):
        return f"{self.numero or 'Borrador'} - {self.get_tipo_display()}"

    @property
    def es_entrada(self):
        return self.tipo in self.ENTRADAS

    @property
    def subtotal(self):
        return sum((i.valor for i in self.items.all()), CERO)

    @property
    def iva(self):
        return sum((i.valor_iva for i in self.items.all()), CERO)

    @property
    def total(self):
        return self.subtotal + self.iva


class ItemDocumento(models.Model):
    documento = models.ForeignKey(DocumentoAlmacen, on_delete=models.CASCADE, related_name="items")
    material = models.ForeignKey("operaciones.Material", on_delete=models.PROTECT, verbose_name="Elemento")
    cantidad = models.DecimalField(max_digits=12, decimal_places=2)
    costo_unitario = models.DecimalField("Costo unitario (sin IVA)", max_digits=14, decimal_places=4, default=CERO,
                                         help_text="En salidas se usa el costo promedio del kardex.")
    iva_pct = models.DecimalField("IVA (%)", max_digits=5, decimal_places=2, default=CERO)

    class Meta:
        verbose_name = "elemento del documento"
        verbose_name_plural = "elementos del documento"

    def __str__(self):
        return f"{self.material} x {self.cantidad}"

    @property
    def valor(self):
        return (self.cantidad * self.costo_unitario).quantize(Decimal("0.01"))

    @property
    def valor_iva(self):
        return (self.valor * self.iva_pct / 100).quantize(Decimal("1"))


class TomaFisica(models.Model):
    ESTADOS = [("ABIERTA", "Abierta (contando)"), ("APLICADA", "Aplicada con ajustes"), ("ANULADA", "Anulada")]
    fecha = models.DateField(default=timezone.localdate)
    bodega = models.ForeignKey(Bodega, on_delete=models.PROTECT)
    responsables = models.CharField("Responsables del conteo", max_length=255, blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="ABIERTA")
    observacion = models.TextField(blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "toma física de inventario"
        verbose_name_plural = "tomas físicas de inventario"

    def __str__(self):
        return f"Toma física {self.bodega} {self.fecha:%d/%m/%Y}"


class ItemToma(models.Model):
    toma = models.ForeignKey(TomaFisica, on_delete=models.CASCADE, related_name="items")
    material = models.ForeignKey("operaciones.Material", on_delete=models.PROTECT)
    cantidad_sistema = models.DecimalField(max_digits=12, decimal_places=2, default=CERO)
    cantidad_contada = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    class Meta:
        unique_together = [("toma", "material")]
        ordering = ["material__nombre"]

    @property
    def diferencia(self):
        return (self.cantidad_contada - self.cantidad_sistema) if self.cantidad_contada is not None else None


# ------------------------------------------------------------------------------------ activos fijos
class GrupoActivo(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    vida_util_meses = models.PositiveIntegerField("Vida útil (meses)", default=120)
    depreciable = models.BooleanField(default=True, help_text="Los terrenos no se deprecian.")
    cuenta_activo = models.ForeignKey("contabilidad.CuentaContable", on_delete=models.PROTECT, related_name="+")
    cuenta_depreciacion = models.ForeignKey("contabilidad.CuentaContable", on_delete=models.PROTECT,
                                            related_name="+", null=True, blank=True,
                                            help_text="Depreciación acumulada. Vacío = DEPRECIACION_ACUM.")
    cuenta_gasto = models.ForeignKey("contabilidad.CuentaContable", on_delete=models.PROTECT, related_name="+",
                                     null=True, blank=True,
                                     help_text="Gasto o costo de depreciación. Vacío = COSTO_DEPRECIACION.")

    class Meta:
        ordering = ["nombre"]
        verbose_name = "grupo de activos"
        verbose_name_plural = "grupos de activos fijos"

    def __str__(self):
        return self.nombre


class Activo(models.Model):
    ESTADOS = [("SERVICIO", "En servicio"), ("BODEGA", "En bodega"), ("MANTENIMIENTO", "En mantenimiento"),
               ("BAJA", "Dado de baja")]
    placa = models.CharField("Placa / código", max_length=30, unique=True)
    nombre = models.CharField("Descripción", max_length=200)
    grupo = models.ForeignKey(GrupoActivo, on_delete=models.PROTECT)
    marca = models.CharField(max_length=60, blank=True)
    modelo = models.CharField(max_length=60, blank=True)
    serial = models.CharField(max_length=60, blank=True)
    fecha_adquisicion = models.DateField("Fecha de adquisición", default=timezone.localdate)
    fecha_inicio_uso = models.DateField("Inicio de uso (depreciación)", default=timezone.localdate)
    costo = models.DecimalField("Costo histórico", max_digits=16, decimal_places=2)
    valor_residual = models.DecimalField("Valor residual", max_digits=16, decimal_places=2, default=CERO)
    vida_util_meses = models.PositiveIntegerField("Vida útil (meses)", null=True, blank=True,
                                                  help_text="Vacío = la del grupo.")
    depreciacion_acumulada = models.DecimalField(max_digits=16, decimal_places=2, default=CERO, editable=False)
    tercero = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, null=True, blank=True,
                                related_name="+", verbose_name="Proveedor")
    documento_ingreso = models.CharField("Factura / documento de ingreso", max_length=60, blank=True)
    dependencia = models.CharField(max_length=100, blank=True)
    responsable = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="activos_a_cargo", verbose_name="Funcionario responsable")
    ubicacion = models.CharField("Ubicación", max_length=150, blank=True)
    estado = models.CharField(max_length=15, choices=ESTADOS, default="SERVICIO")
    fecha_baja = models.DateField(null=True, blank=True, editable=False)
    observacion = models.TextField(blank=True)

    class Meta:
        ordering = ["placa"]
        verbose_name = "activo fijo"
        verbose_name_plural = "activos fijos"

    def __str__(self):
        return f"{self.placa} - {self.nombre}"

    @property
    def vida_util(self):
        return self.vida_util_meses or self.grupo.vida_util_meses

    @property
    def valor_en_libros(self):
        return self.costo - self.depreciacion_acumulada

    @property
    def cuota_mensual(self):
        if not self.grupo.depreciable or not self.vida_util:
            return CERO
        return ((self.costo - self.valor_residual) / self.vida_util).quantize(Decimal("0.01"))


class MovimientoActivo(models.Model):
    TIPOS = [("INGRESO", "Ingreso"), ("ASIGNACION", "Asignación a funcionario"), ("TRASLADO", "Traslado"),
             ("REINTEGRO", "Reintegro al almacén"), ("MANTENIMIENTO", "Mantenimiento"), ("BAJA", "Baja")]
    activo = models.ForeignKey(Activo, on_delete=models.CASCADE, related_name="movimientos")
    tipo = models.CharField(max_length=15, choices=TIPOS)
    fecha = models.DateField(default=timezone.localdate)
    responsable = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, null=True, blank=True)
    dependencia = models.CharField(max_length=100, blank=True)
    acta = models.CharField("Acta / documento", max_length=60, blank=True)
    observacion = models.CharField(max_length=255, blank=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "movimiento de activo"
        verbose_name_plural = "movimientos de activos"


class Depreciacion(models.Model):
    anio = models.PositiveIntegerField("Año")
    mes = models.PositiveSmallIntegerField()
    total = models.DecimalField(max_digits=16, decimal_places=2, default=CERO)
    comprobante = models.ForeignKey("contabilidad.Comprobante", on_delete=models.SET_NULL, null=True,
                                    related_name="+")
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("anio", "mes")]
        ordering = ["-anio", "-mes"]
        verbose_name = "depreciación mensual"
        verbose_name_plural = "depreciaciones mensuales"

    def __str__(self):
        return f"Depreciación {self.anio}-{self.mes:02d}"


class DetalleDepreciacion(models.Model):
    depreciacion = models.ForeignKey(Depreciacion, on_delete=models.CASCADE, related_name="detalle")
    activo = models.ForeignKey(Activo, on_delete=models.PROTECT, related_name="depreciaciones")
    valor = models.DecimalField(max_digits=16, decimal_places=2)


class OrdenCompra(models.Model):
    ESTADOS = [("BORRADOR", "Borrador"), ("APROBADA", "Aprobada"), ("PARCIAL", "Recibida parcialmente"),
               ("RECIBIDA", "Recibida"), ("ANULADA", "Anulada")]
    numero = models.CharField(max_length=30, unique=True, editable=False)
    fecha = models.DateField(default=timezone.localdate)
    proveedor = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, related_name="ordenes_compra")
    contrato = models.ForeignKey("contratacion.Contrato", on_delete=models.SET_NULL, null=True, blank=True)
    registro_presupuestal = models.ForeignKey("presupuesto.RegistroPresupuestal", on_delete=models.PROTECT, null=True,
                                              blank=True, related_name="+")
    bodega = models.ForeignKey(Bodega, on_delete=models.PROTECT)
    lugar_entrega = models.CharField(max_length=200, blank=True)
    plazo_entrega = models.CharField(max_length=100, blank=True)
    observacion = models.TextField(blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="BORRADOR")

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "orden de compra"
        verbose_name_plural = "órdenes de compra"

    def __str__(self):
        return f"{self.numero} {self.proveedor.nombre}"

    def save(self, *a, **k):
        if not self.numero:
            from core.models import Consecutivo
            self.numero = Consecutivo.siguiente("ORDEN_COMPRA", "OC")
        super().save(*a, **k)

    @property
    def total(self):
        return sum((i.cantidad * i.costo_unitario * (1 + i.iva_pct / 100) for i in self.items.all()), CERO)


class ItemOrdenCompra(models.Model):
    orden = models.ForeignKey(OrdenCompra, on_delete=models.CASCADE, related_name="items")
    material = models.ForeignKey("operaciones.Material", on_delete=models.PROTECT, verbose_name="Elemento")
    cantidad = models.DecimalField(max_digits=12, decimal_places=2)
    costo_unitario = models.DecimalField(max_digits=14, decimal_places=4)
    iva_pct = models.DecimalField("IVA (%)", max_digits=5, decimal_places=2, default=CERO)
    recibido = models.DecimalField(max_digits=12, decimal_places=2, default=CERO, editable=False)

    @property
    def pendiente(self):
        return self.cantidad - self.recibido
