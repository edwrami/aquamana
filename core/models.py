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

    # Naturaleza jurídica y marco normativo (el administrador lo escoge; el sistema se ajusta)
    NATURALEZAS = [("OFICIAL", "Oficial (municipal / departamental / EICE)"),
                   ("MIXTA", "Mixta"),
                   ("PRIVADA", "Privada (S.A. E.S.P.)"),
                   ("COMUNITARIA", "Organización comunitaria / junta de acueducto / asociación de usuarios")]
    MARCOS = [("CGN_EMPRESAS", "CGN - Marco para empresas que no cotizan (Res. 414/2014 y 139/2015)"),
              ("NIIF_PLENAS", "NIIF plenas - Grupo 1"),
              ("NIIF_PYMES", "NIIF para las Pymes - Grupo 2 (Decreto 2420/2015)"),
              ("SIMPLIFICADA", "Contabilidad simplificada - Grupo 3 (microempresas)")]
    naturaleza = models.CharField("Naturaleza jurídica", max_length=12, choices=NATURALEZAS, default="OFICIAL")
    marco_contable = models.CharField("Marco contable", max_length=12, choices=MARCOS, default="CGN_EMPRESAS",
                                      help_text="Define el catálogo de cuentas base y los estados financieros.")
    maneja_presupuesto = models.BooleanField(
        "Maneja presupuesto público", default=True,
        help_text="Obligatorio para empresas oficiales (Decreto 115/1996, compilado en el Decreto 1068/2015). "
                  "Activa CDP, registro presupuestal, obligación y pago.")
    servicio_acueducto = models.BooleanField("Presta acueducto", default=True)
    servicio_alcantarillado = models.BooleanField("Presta alcantarillado", default=True)
    servicio_aseo = models.BooleanField("Presta aseo", default=False)
    responsable_iva = models.BooleanField("Responsable de IVA", default=False)
    agente_retencion = models.BooleanField("Agente de retención en la fuente", default=True)
    agente_reteiva = models.BooleanField("Agente de retención de IVA", default=False)
    agente_reteica = models.BooleanField("Agente de retención de ICA", default=False)
    gran_contribuyente = models.BooleanField(default=False)
    autorretenedor = models.BooleanField(default=False)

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

    @property
    def es_oficial(self):
        return self.naturaleza in ("OFICIAL", "MIXTA")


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
