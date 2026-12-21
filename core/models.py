from decimal import Decimal

from django.db import models, transaction


class Empresa(models.Model):
    """Datos de la empresa y parámetros generales del negocio (registro único)."""

    nombre = models.CharField("Razón social", max_length=200,
                              default="Empresa de Servicios Públicos de Acueducto y Alcantarillado E.S.P.")
    sigla = models.CharField(max_length=30, default="ESP")
    nit = models.CharField("NIT", max_length=30, default="900.000.000-0")
    direccion = models.CharField("Dirección", max_length=200, default="Calle principal")
    telefono = models.CharField("Teléfono", max_length=50, default="")
    linea_atencion = models.CharField("Línea de atención / daños", max_length=50, default="")
    email = models.EmailField("Correo", blank=True)
    municipio = models.CharField(max_length=100, default="Municipio")
    departamento = models.CharField(max_length=100, default="Departamento")
    codigo_sui = models.CharField("Código SUI", max_length=30, blank=True)

    # Parámetros comerciales (regulación CRA)
    consumo_basico_m3 = models.PositiveIntegerField("Límite consumo básico (m³)", default=16)
    consumo_complementario_m3 = models.PositiveIntegerField("Límite consumo complementario (m³)", default=32)
    recargo_suntuario_pct = models.DecimalField("Recargo consumo suntuario (%)", max_digits=6,
                                                decimal_places=2, default=Decimal("0"))
    tasa_mora_mensual = models.DecimalField("Interés de mora mensual (%)", max_digits=5,
                                            decimal_places=2, default=Decimal("1.50"))
    dias_para_pago = models.PositiveIntegerField("Días para pago oportuno", default=15)
    facturas_para_suspension = models.PositiveIntegerField("Facturas vencidas para suspender", default=2)
    valor_reconexion = models.DecimalField("Valor reconexión", max_digits=12, decimal_places=2,
                                           default=Decimal("45000"))
    desviacion_critica_pct = models.DecimalField("Desviación para crítica (%)", max_digits=6,
                                                 decimal_places=2, default=Decimal("35"))
    meses_promedio = models.PositiveIntegerField("Meses para consumo promedio", default=6)
    dias_habiles_pqr = models.PositiveIntegerField("Días hábiles para responder PQR", default=15)
    prefijo_factura = models.CharField("Prefijo de factura", max_length=10, default="FV")
    mensaje_factura = models.TextField(
        "Mensaje en factura", blank=True,
        default="Cuide el agua. Reporte fugas y daños a nuestra línea de atención.")

    class Meta:
        verbose_name = "Empresa y parámetros"
        verbose_name_plural = "Empresa y parámetros"

    def __str__(self):
        return self.nombre

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class Consecutivo(models.Model):
    """Numeración controlada para facturas, recibos, radicados, órdenes, etc."""

    clave = models.CharField(max_length=40, unique=True)
    valor = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "Consecutivo"

    def __str__(self):
        return f"{self.clave}: {self.valor}"

    @classmethod
    def siguiente(cls, clave, prefijo=None, ancho=6):
        with transaction.atomic():
            obj, _ = cls.objects.select_for_update().get_or_create(clave=clave)
            obj.valor += 1
            obj.save(update_fields=["valor"])
            numero = obj.valor
        prefijo = prefijo if prefijo is not None else clave
        return f"{prefijo}-{numero:0{ancho}d}"
