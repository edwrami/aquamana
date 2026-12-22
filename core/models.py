import datetime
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
              ("SIMPLIFICADA", "Contabilidad simplificada - Grupo 3 (microempresas)"),
              ("CGN_GOBIERNO", "CGN - Marco para entidades de gobierno (Res. 533/2015) - alcaldías")]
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
    modulo_tributos = models.BooleanField("Administra impuesto predial e industria y comercio", default=False,
                                          help_text="Alcaldías que prestan los servicios directamente.")
    modulo_planeacion = models.BooleanField("Seguimiento al plan de desarrollo / plan de acción", default=False)
    responsable_iva = models.BooleanField("Responsable de IVA", default=False)
    agente_retencion = models.BooleanField("Agente de retención en la fuente", default=True)
    agente_reteiva = models.BooleanField("Agente de retención de IVA", default=False)
    agente_reteica = models.BooleanField("Agente de retención de ICA", default=False)
    gran_contribuyente = models.BooleanField(default=False)
    autorretenedor = models.BooleanField(default=False)
    exonerada_aportes = models.BooleanField(
        "Exonerada de salud, ICBF y SENA (art. 114-1 E.T.)", default=False,
        help_text="Solo sociedades y personas jurídicas declarantes de renta, para trabajadores que devenguen "
                  "menos de 10 salarios mínimos. Las entidades oficiales normalmente no aplican.")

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
        """Siguiente número. Con servidor local + nube, el número sale de un bloque reservado en la nube (el
        contador único está allá), así la oficina y la nube nunca repiten un número, ni siquiera sin internet."""
        from django.conf import settings
        prefijo = prefijo if prefijo is not None else clave
        if settings.SIAA_MODO == "servidor" and "nube" in settings.DATABASES:
            numero = BloqueConsecutivo.tomar(clave)
        else:
            with transaction.atomic():
                obj, _ = cls.objects.select_for_update().get_or_create(clave=clave)
                obj.valor += 1
                obj.save(update_fields=["valor"])
                numero = obj.valor
        return f"{prefijo}-{numero:0{ancho}d}"


class BloqueConsecutivo(models.Model):
    """Rango de números reservado en la nube para este servidor local."""

    clave = models.CharField(max_length=40, db_index=True)
    desde = models.PositiveBigIntegerField()
    hasta = models.PositiveBigIntegerField()
    actual = models.PositiveBigIntegerField(default=0)

    class Meta:
        ordering = ["clave", "desde"]

    TAMANO = 200

    @classmethod
    def reservar(cls, clave, tamano=None):
        """Reserva un bloque en el contador de la nube (requiere conexión)."""
        tamano = tamano or cls.TAMANO
        with transaction.atomic(using="nube"):
            obj, _ = Consecutivo.objects.using("nube").select_for_update().get_or_create(clave=clave)
            desde = obj.valor + 1
            obj.valor += tamano
            obj.save(using="nube", update_fields=["valor"])
        return cls.objects.create(clave=clave, desde=desde, hasta=desde + tamano - 1, actual=desde - 1)

    @classmethod
    def disponibles(cls, clave):
        return sum(b.hasta - b.actual for b in cls.objects.filter(clave=clave))

    @classmethod
    def tomar(cls, clave):
        with transaction.atomic():
            b = cls.objects.select_for_update().filter(clave=clave).extra(where=["actual < hasta"]).order_by("desde").first()
            if not b:
                try:
                    b = cls.reservar(clave)
                except Exception:
                    # sin internet y sin bloque: se usa el contador local de respaldo (números desde 900.000.000,
                    # imposibles de repetir con la nube) y se avisa en la sincronización
                    obj, _ = Consecutivo.objects.select_for_update().get_or_create(clave=f"LOCAL:{clave}")
                    obj.valor = max(obj.valor, 900_000_000) + 1
                    obj.save(update_fields=["valor"])
                    return obj.valor
            b.actual += 1
            b.save(update_fields=["actual"])
            return b.actual


class Dependencia(models.Model):
    """Área de la organización (gerencia, comercial, almacén, tesorería...). La crea el administrador y define
    qué puede hacer: sus permisos se guardan en un grupo de Django que se asigna a sus funcionarios."""

    codigo = models.CharField("Código (TRD)", max_length=20, unique=True,
                              help_text="Código de la dependencia para la tabla de retención documental.")
    nombre = models.CharField(max_length=120, unique=True)
    descripcion = models.TextField("Funciones", blank=True)
    padre = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="hijas",
                              verbose_name="Depende de")
    jefe = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
                             verbose_name="Jefe / responsable")
    grupo = models.OneToOneField("auth.Group", on_delete=models.PROTECT, related_name="dependencia",
                                 editable=False)
    solo_sus_registros = models.BooleanField(
        "Solo ve los documentos de su dependencia", default=False,
        help_text="En correspondencia, PQR asignadas y solicitudes de almacén ve solo lo de su dependencia.")
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["codigo"]
        verbose_name = "dependencia"
        verbose_name_plural = "dependencias"

    def __str__(self):
        return f"{self.codigo} {self.nombre}"

    def save(self, *args, **kwargs):
        from django.contrib.auth.models import Group
        if not self.grupo_id:
            self.grupo = Group.objects.get_or_create(name=self.nombre[:150])[0]
        elif self.grupo.name != self.nombre[:150]:
            self.grupo.name = self.nombre[:150]
            self.grupo.save(update_fields=["name"])
        super().save(*args, **kwargs)


class PerfilUsuario(models.Model):
    usuario = models.OneToOneField("auth.User", on_delete=models.CASCADE, related_name="perfil")
    dependencia = models.ForeignKey(Dependencia, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="funcionarios")
    cargo = models.CharField(max_length=120, blank=True)
    documento = models.CharField("Documento de identidad", max_length=20, blank=True)
    telefono = models.CharField(max_length=50, blank=True)
    token_respaldo = models.CharField(max_length=64, blank=True, editable=False)
    rutas = models.ManyToManyField("suscriptores.Ruta", blank=True, related_name="+",
                                   help_text="Solo ve suscriptores, lecturas y facturas de estas rutas. Vacío = todas.")
    puntos = models.ManyToManyField("recaudo.PuntoRecaudo", blank=True, related_name="+",
                                    verbose_name="Puntos de recaudo", help_text="Vacío = todos.")
    bodegas = models.ManyToManyField("almacen.Bodega", blank=True, related_name="+", help_text="Vacío = todas.")
    dependencias = models.ManyToManyField("Dependencia", blank=True, related_name="+",
                                          verbose_name="Dependencias cuya información ve",
                                          help_text="Correspondencia, expedientes, contratos y empleados. Vacío = todas.")

    class Meta:
        verbose_name = "perfil de usuario"
        verbose_name_plural = "perfiles de usuario"

    def __str__(self):
        return f"{self.usuario} - {self.dependencia or 'sin dependencia'}"


class Auditoria(models.Model):
    """Rastro de auditoría: quién creó, modificó o borró cada registro y cuándo."""

    ACCIONES = [("C", "Creó"), ("M", "Modificó"), ("B", "Borró"), ("I", "Ingresó"), ("S", "Salió")]
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    usuario = models.CharField(max_length=150, blank=True, db_index=True)
    ip = models.CharField(max_length=45, blank=True)
    accion = models.CharField(max_length=1, choices=ACCIONES)
    modelo = models.CharField(max_length=100, db_index=True)
    objeto_id = models.CharField(max_length=64, blank=True)
    descripcion = models.CharField(max_length=255, blank=True)
    datos = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "registro de auditoría"
        verbose_name_plural = "auditoría"

    def __str__(self):
        return f"{self.fecha:%Y-%m-%d %H:%M} {self.usuario} {self.get_accion_display()} {self.modelo} {self.objeto_id}"


class ConfiguracionRespaldo(models.Model):
    FRECUENCIAS = [("APAGADO", "Desactivado"), ("HORAS", "Cada cierto número de horas"), ("DIARIO", "Todos los días"),
                   ("SEMANAL", "Una vez por semana"), ("MENSUAL", "Una vez al mes")]
    DIAS = [(0, "Lunes"), (1, "Martes"), (2, "Miércoles"), (3, "Jueves"), (4, "Viernes"), (5, "Sábado"), (6, "Domingo")]
    frecuencia = models.CharField(max_length=10, choices=FRECUENCIAS, default="DIARIO")
    cada_horas = models.PositiveSmallIntegerField("Cada cuántas horas", default=6)
    hora = models.TimeField("Hora del respaldo", default=datetime.time(22, 0))
    dia_semana = models.PositiveSmallIntegerField("Día de la semana", choices=DIAS, default=4)
    dia_mes = models.PositiveSmallIntegerField("Día del mes", default=1)
    carpeta = models.CharField("Carpeta del computador servidor donde se guardan", max_length=300, blank=True,
                               help_text="Vacío = Escritorio\\SIAA_Archivos\\respaldos_completos. Puede ser un disco "
                                         "externo, por ejemplo E:\\Respaldos SIAA.")
    subir_nube = models.BooleanField("Guardar también una copia en Supabase", default=True)
    incluir_archivos = models.BooleanField("Incluir fotos y documentos escaneados", default=True)
    conservar = models.PositiveSmallIntegerField("Cuántas copias conservar", default=15)

    class Meta:
        verbose_name = "configuración de respaldos"

    def save(self, *a, **k):
        self.pk = 1
        super().save(*a, **k)

    @classmethod
    def get(cls):
        return cls.objects.get_or_create(pk=1)[0]


class RespaldoCompleto(models.Model):
    fecha = models.DateTimeField(auto_now_add=True)
    origen = models.CharField(max_length=12, default="PROGRAMADO")
    archivo = models.CharField(max_length=400)
    tamano = models.PositiveBigIntegerField(default=0)
    huella = models.CharField(max_length=64, blank=True)
    en_nube = models.CharField("Ruta en Supabase", max_length=300, blank=True)
    partes_nube = models.PositiveSmallIntegerField(default=0)
    estado = models.CharField(max_length=12, default="OK")
    mensaje = models.TextField(blank=True)
    usuario = models.CharField(max_length=150, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "respaldo completo"
        verbose_name_plural = "respaldos completos"
