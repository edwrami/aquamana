"""Documentos electrónicos DIAN: documento equivalente electrónico de servicios públicos domiciliarios (Res. DIAN
000165 de 2023, compilada en la Res. 000227 de 2025), factura electrónica de venta, notas, documento soporte en
adquisiciones a no obligados a facturar (Res. 000167 de 2021) y documento soporte de pago de nómina electrónica
(Res. 000013 de 2021). SIAA arma cada documento y lo entrega al proveedor tecnológico contratado (o al software
propio habilitado), que lo firma, lo envía a la DIAN y devuelve el CUFE/CUDE, el XML y el código QR."""
from django.conf import settings
from django.db import models

TIPOS = [("DE_SPD", "Documento equivalente electrónico de servicios públicos (DE-SPD)"),
         ("FACTURA", "Factura electrónica de venta"),
         ("NOTA_AJUSTE", "Nota de ajuste al documento equivalente"),
         ("NOTA_CREDITO", "Nota crédito electrónica"), ("NOTA_DEBITO", "Nota débito electrónica"),
         ("DOC_SOPORTE", "Documento soporte en adquisiciones a no obligados a facturar"),
         ("NOMINA", "Documento soporte de pago de nómina electrónica")]


class ConfiguracionDIAN(models.Model):
    MODOS = [("APAGADO", "Apagado (no se generan documentos electrónicos)"),
             ("API", "Proveedor tecnológico por API (envío automático)"),
             ("ARCHIVO", "Archivos para cargar en el portal del proveedor (envío manual)")]
    AMBIENTES = [("HABILITACION", "Habilitación / pruebas"), ("PRODUCCION", "Producción")]
    modo = models.CharField(max_length=10, choices=MODOS, default="APAGADO")
    ambiente = models.CharField(max_length=12, choices=AMBIENTES, default="HABILITACION")
    proveedor = models.CharField("Proveedor tecnológico", max_length=120, blank=True)
    url_api = models.URLField("Dirección del API del proveedor", blank=True)
    variable_token = models.CharField(
        "Variable de .env con el token del proveedor", max_length=60, default="DIAN_PROVEEDOR_TOKEN",
        help_text="El token no se guarda en la base de datos: escríbalo en el archivo .env del servidor.")
    usuario_api = models.CharField("Usuario del API (si lo pide)", max_length=120, blank=True)
    test_set_id = models.CharField("TestSetId (habilitación)", max_length=80, blank=True)
    software_id = models.CharField("Identificador del software", max_length=80, blank=True)
    responsabilidades = models.CharField("Responsabilidades fiscales (RUT)", max_length=120, default="R-99-PN",
                                         help_text="Ej.: O-13 (gran contribuyente), O-15 (autorretenedor), "
                                                   "O-23 (agente de retención IVA), R-99-PN (no aplica).")
    correo_recepcion = models.EmailField("Correo de recepción de documentos", blank=True)
    tipo_servicios = models.CharField("Documento para servicios públicos", max_length=12,
                                      choices=[("DE_SPD", "Documento equivalente electrónico SPD"),
                                               ("FACTURA", "Factura electrónica de venta")], default="DE_SPD")
    documento_soporte = models.BooleanField("Generar documento soporte en compras a no obligados", default=True)
    nomina_electronica = models.BooleanField("Generar nómina electrónica", default=True)

    class Meta:
        verbose_name = "configuración DIAN"
        verbose_name_plural = "configuración DIAN"

    def __str__(self):
        return f"DIAN: {self.get_modo_display()} ({self.get_ambiente_display()})"

    def save(self, *a, **k):
        self.pk = 1
        super().save(*a, **k)

    @classmethod
    def get(cls):
        return cls.objects.get_or_create(pk=1)[0]

    @property
    def activa(self):
        return self.modo != "APAGADO"


class Numeracion(models.Model):
    """Resolución de numeración autorizada por la DIAN (se solicita en el portal de la DIAN / Muisca)."""

    tipo = models.CharField(max_length=12, choices=TIPOS)
    prefijo = models.CharField(max_length=4)
    resolucion = models.CharField("Número de resolución", max_length=30)
    fecha_resolucion = models.DateField()
    desde = models.PositiveBigIntegerField()
    hasta = models.PositiveBigIntegerField()
    vigente_desde = models.DateField()
    vigente_hasta = models.DateField()
    clave_tecnica = models.CharField(max_length=120, blank=True)
    actual = models.PositiveBigIntegerField("Último número usado", default=0)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["tipo", "-vigente_desde"]
        verbose_name = "numeración autorizada"
        verbose_name_plural = "numeraciones autorizadas (resoluciones DIAN)"

    def __str__(self):
        return f"{self.get_tipo_display()} {self.prefijo} {self.desde}-{self.hasta} (Res. {self.resolucion})"

    @property
    def disponibles(self):
        return self.hasta - max(self.actual, self.desde - 1)


class DocumentoElectronico(models.Model):
    ESTADOS = [("PENDIENTE", "Pendiente de envío"), ("ENVIADO", "Enviado al proveedor"),
               ("ACEPTADO", "Validado por la DIAN"), ("RECHAZADO", "Rechazado"), ("ERROR", "Error de envío")]
    tipo = models.CharField(max_length=12, choices=TIPOS)
    numero = models.CharField(max_length=30, blank=True)
    numeracion = models.ForeignKey(Numeracion, on_delete=models.PROTECT, null=True, blank=True)
    fecha = models.DateTimeField(auto_now_add=True)
    factura = models.ForeignKey("facturacion.Factura", on_delete=models.PROTECT, null=True, blank=True,
                                related_name="documentos_dian")
    cuenta_por_pagar = models.ForeignKey("tesoreria.CuentaPorPagar", on_delete=models.PROTECT, null=True, blank=True,
                                         related_name="documentos_dian")
    liquidacion_nomina = models.ForeignKey("nomina.Liquidacion", on_delete=models.PROTECT, null=True, blank=True,
                                           related_name="documentos_dian")
    referencia = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True,
                                   verbose_name="Documento que ajusta (notas)")
    contenido = models.JSONField("Datos enviados", default=dict)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="PENDIENTE")
    cufe = models.CharField("CUFE / CUDE / CUNE", max_length=120, blank=True)
    qr = models.TextField("Texto o enlace del QR", blank=True)
    xml = models.FileField(upload_to="dian/%Y/%m/", blank=True)
    respuesta = models.JSONField(default=dict, blank=True)
    mensajes = models.TextField(blank=True)
    intentos = models.PositiveIntegerField(default=0)
    enviado = models.DateTimeField(null=True, blank=True)
    validado = models.DateTimeField(null=True, blank=True)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "documento electrónico"
        verbose_name_plural = "documentos electrónicos DIAN"

    def __str__(self):
        return f"{self.get_tipo_display()} {self.numero}"
