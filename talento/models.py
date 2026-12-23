"""Talento humano: planta de cargos y manual de funciones, hoja de vida, contratos, situaciones administrativas
(vacaciones, incapacidades, licencias) conectadas con la nómina, seguridad y salud en el trabajo, capacitación,
bienestar, evaluación del desempeño y procesos disciplinarios.

El empleado es el mismo de Nómina (nomina.Empleado): aquí se completa todo lo que no es liquidación."""
import datetime
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

CERO = Decimal("0")


def ruta_talento(instancia, nombre):
    emp = getattr(instancia, "empleado_id", None) or "general"
    return f"talento/{emp}/{timezone.now():%Y}/{nombre}"


class Cargo(models.Model):
    """Planta de personal y manual específico de funciones y competencias."""

    NIVELES = [("DIRECTIVO", "Directivo"), ("ASESOR", "Asesor"), ("PROFESIONAL", "Profesional"),
               ("TECNICO", "Técnico"), ("ASISTENCIAL", "Asistencial"), ("OPERATIVO", "Operativo")]
    codigo = models.CharField("Código", max_length=20, unique=True)
    denominacion = models.CharField("Denominación del cargo", max_length=120)
    nivel = models.CharField(max_length=12, choices=NIVELES, default="ASISTENCIAL")
    grado = models.CharField(max_length=10, blank=True)
    dependencia = models.ForeignKey("core.Dependencia", on_delete=models.SET_NULL, null=True, blank=True)
    jefe_inmediato = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name="subordinados", verbose_name="Cargo del jefe inmediato")
    plazas = models.PositiveSmallIntegerField("Número de plazas", default=1)
    salario_asignado = models.DecimalField("Asignación básica mensual", max_digits=14, decimal_places=2,
                                           default=CERO)
    proposito = models.TextField("Propósito principal", blank=True)
    funciones = models.TextField("Funciones esenciales", blank=True, help_text="Una función por línea.")
    competencias = models.TextField("Competencias comportamentales", blank=True)
    requisitos_estudio = models.TextField("Requisitos de estudio", blank=True)
    requisitos_experiencia = models.TextField("Requisitos de experiencia", blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["codigo"]
        verbose_name = "cargo"
        verbose_name_plural = "planta de cargos"

    def __str__(self):
        return f"{self.codigo} {self.denominacion}"

    @property
    def ocupadas(self):
        return self.empleados.filter(activo=True).count()

    @property
    def vacantes(self):
        return max(self.plazas - self.ocupadas, 0)

    def lista_funciones(self):
        return [f.strip(" -•\t") for f in self.funciones.splitlines() if f.strip()]


class HojaVida(models.Model):
    SEXOS = [("F", "Femenino"), ("M", "Masculino"), ("O", "Otro / no informa")]
    ESTADOS_CIVILES = [("SOLTERO", "Soltero(a)"), ("CASADO", "Casado(a)"), ("UNION", "Unión libre"),
                       ("SEPARADO", "Separado(a) / divorciado(a)"), ("VIUDO", "Viudo(a)")]
    SANGRE = [(x, x) for x in ("O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-")]
    NIVELES = [("PRIMARIA", "Primaria"), ("BACHILLER", "Bachiller"), ("TECNICO", "Técnico"),
               ("TECNOLOGO", "Tecnólogo"), ("PROFESIONAL", "Profesional"), ("ESPECIALIZACION", "Especialización"),
               ("MAESTRIA", "Maestría"), ("DOCTORADO", "Doctorado"), ("NINGUNO", "Ninguno")]
    empleado = models.OneToOneField("nomina.Empleado", on_delete=models.CASCADE, related_name="hoja_vida")
    foto = models.FileField(upload_to=ruta_talento, blank=True)
    fecha_nacimiento = models.DateField(null=True, blank=True)
    lugar_nacimiento = models.CharField(max_length=100, blank=True)
    lugar_expedicion = models.CharField("Lugar de expedición del documento", max_length=100, blank=True)
    sexo = models.CharField(max_length=1, choices=SEXOS, blank=True)
    estado_civil = models.CharField(max_length=10, choices=ESTADOS_CIVILES, blank=True)
    grupo_sanguineo = models.CharField("Grupo sanguíneo y RH", max_length=3, choices=SANGRE, blank=True)
    libreta_militar = models.CharField(max_length=30, blank=True)
    barrio = models.CharField(max_length=100, blank=True)
    celular = models.CharField(max_length=30, blank=True)
    correo_personal = models.EmailField(blank=True)
    nivel_educativo = models.CharField("Máximo nivel educativo", max_length=16, choices=NIVELES, blank=True)
    profesion = models.CharField("Profesión u oficio", max_length=120, blank=True)
    tarjeta_profesional = models.CharField(max_length=40, blank=True)
    contacto_emergencia = models.CharField("En caso de emergencia avisar a", max_length=120, blank=True)
    telefono_emergencia = models.CharField(max_length=30, blank=True)
    parentesco_emergencia = models.CharField(max_length=40, blank=True)
    talla_camisa = models.CharField(max_length=6, blank=True)
    talla_pantalon = models.CharField("Talla de pantalón", max_length=6, blank=True)
    talla_calzado = models.CharField(max_length=6, blank=True)
    observaciones = models.TextField(blank=True)

    class Meta:
        ordering = ["empleado__tercero__nombre"]
        verbose_name = "hoja de vida"
        verbose_name_plural = "hojas de vida"

    def __str__(self):
        return f"Hoja de vida {self.empleado.tercero.nombre}"

    @property
    def edad(self):
        if not self.fecha_nacimiento:
            return None
        h, n = timezone.localdate(), self.fecha_nacimiento
        return h.year - n.year - ((h.month, h.day) < (n.month, n.day))


class Familiar(models.Model):
    PARENTESCOS = [("CONYUGE", "Cónyuge o compañero(a)"), ("HIJO", "Hijo(a)"), ("PADRE", "Padre / madre"),
                   ("HERMANO", "Hermano(a)"), ("OTRO", "Otro")]
    empleado = models.ForeignKey("nomina.Empleado", on_delete=models.CASCADE, related_name="familiares")
    nombre = models.CharField(max_length=150)
    documento = models.CharField(max_length=20, blank=True)
    parentesco = models.CharField(max_length=10, choices=PARENTESCOS)
    fecha_nacimiento = models.DateField(null=True, blank=True)
    beneficiario_eps = models.BooleanField("Beneficiario en EPS", default=False)
    beneficiario_caja = models.BooleanField("Beneficiario en caja de compensación", default=False)
    dependiente_retencion = models.BooleanField("Dependiente para retención en la fuente", default=False)

    class Meta:
        ordering = ["empleado", "parentesco", "nombre"]
        verbose_name = "familiar"
        verbose_name_plural = "núcleo familiar"

    def __str__(self):
        return f"{self.nombre} ({self.get_parentesco_display()})"


class Estudio(models.Model):
    empleado = models.ForeignKey("nomina.Empleado", on_delete=models.CASCADE, related_name="estudios")
    nivel = models.CharField(max_length=16, choices=HojaVida.NIVELES)
    titulo = models.CharField("Título obtenido", max_length=200)
    institucion = models.CharField(max_length=200)
    fecha_grado = models.DateField(null=True, blank=True)
    graduado = models.BooleanField(default=True)
    soporte = models.FileField("Diploma o acta", upload_to=ruta_talento, blank=True)

    class Meta:
        ordering = ["empleado", "-fecha_grado"]
        verbose_name = "estudio"
        verbose_name_plural = "formación académica"

    def __str__(self):
        return f"{self.titulo} - {self.institucion}"


class Experiencia(models.Model):
    empleado = models.ForeignKey("nomina.Empleado", on_delete=models.CASCADE, related_name="experiencias")
    entidad = models.CharField("Empresa o entidad", max_length=200)
    cargo = models.CharField(max_length=120)
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField(null=True, blank=True)
    funciones = models.TextField(blank=True)
    soporte = models.FileField("Certificación", upload_to=ruta_talento, blank=True)

    class Meta:
        ordering = ["empleado", "-fecha_inicio"]
        verbose_name = "experiencia laboral"
        verbose_name_plural = "experiencia laboral"

    def __str__(self):
        return f"{self.cargo} en {self.entidad}"

    @property
    def meses(self):
        fin = self.fecha_fin or timezone.localdate()
        return max((fin.year - self.fecha_inicio.year) * 12 + fin.month - self.fecha_inicio.month, 0)


class DocumentoEmpleado(models.Model):
    TIPOS = [("IDENTIDAD", "Documento de identidad"), ("RUT", "RUT"), ("CONTRATO", "Contrato / acto de nombramiento"),
             ("AFILIACION", "Afiliación a seguridad social"), ("ANTECEDENTES", "Antecedentes (Procuraduría, "
                                                                               "Contraloría, Policía)"),
             ("BIENES", "Declaración de bienes y rentas"), ("LICENCIA", "Licencia de conducción"),
             ("CERTIFICADO", "Certificado o curso"), ("OTRO", "Otro")]
    empleado = models.ForeignKey("nomina.Empleado", on_delete=models.CASCADE, related_name="documentos")
    tipo = models.CharField(max_length=12, choices=TIPOS)
    descripcion = models.CharField(max_length=200, blank=True)
    archivo = models.FileField(upload_to=ruta_talento, blank=True)
    fecha_expedicion = models.DateField(null=True, blank=True)
    fecha_vencimiento = models.DateField(null=True, blank=True,
                                         help_text="Licencias, cursos de alturas, antecedentes: SIAA avisa 30 días antes.")

    class Meta:
        ordering = ["empleado", "tipo"]
        verbose_name = "documento del empleado"
        verbose_name_plural = "documentos de los empleados"

    def __str__(self):
        return f"{self.get_tipo_display()} {self.descripcion}".strip()


class Contrato(models.Model):
    """Historia de vinculación: contrato inicial, prórrogas, otrosíes y nombramientos."""

    ESTADOS = [("VIGENTE", "Vigente"), ("TERMINADO", "Terminado")]
    empleado = models.ForeignKey("nomina.Empleado", on_delete=models.PROTECT, related_name="contratos")
    numero = models.CharField("Número / acto administrativo", max_length=40)
    tipo = models.CharField(max_length=12, choices=[
        ("INDEFINIDO", "Término indefinido"), ("FIJO", "Término fijo"), ("OBRA", "Obra o labor"),
        ("APRENDIZ", "Aprendiz SENA"), ("OFICIAL", "Trabajador oficial"), ("PUBLICO", "Empleado público"),
        ("PRORROGA", "Prórroga"), ("OTROSI", "Otrosí / modificación")])
    cargo = models.ForeignKey(Cargo, on_delete=models.SET_NULL, null=True, blank=True)
    salario = models.DecimalField(max_digits=14, decimal_places=2)
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField("Fecha de terminación pactada", null=True, blank=True,
                                 help_text="Vacía en término indefinido.")
    periodo_prueba_dias = models.PositiveSmallIntegerField("Periodo de prueba (días)", default=0)
    objeto = models.TextField("Objeto / observaciones", blank=True)
    archivo = models.FileField("Contrato firmado", upload_to=ruta_talento, blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="VIGENTE")

    class Meta:
        ordering = ["-fecha_inicio"]
        verbose_name = "contrato"
        verbose_name_plural = "contratos y vinculaciones"

    def __str__(self):
        return f"{self.numero} {self.empleado.tercero.nombre}"

    @property
    def dias_para_vencer(self):
        if not self.fecha_fin or self.estado != "VIGENTE":
            return None
        return (self.fecha_fin - timezone.localdate()).days

    @property
    def fecha_preaviso(self):
        """Término fijo: el aviso de no prórroga debe darse 30 días antes (art. 46 CST)."""
        return self.fecha_fin - datetime.timedelta(days=30) if self.fecha_fin else None

    @property
    def fin_periodo_prueba(self):
        if not self.periodo_prueba_dias:
            return None
        return self.fecha_inicio + datetime.timedelta(days=self.periodo_prueba_dias - 1)


class Ausencia(models.Model):
    """Situación administrativa: vacaciones, incapacidades, licencias, permisos y suspensiones."""

    TIPOS = [("VACACIONES", "Vacaciones"), ("INC_GENERAL", "Incapacidad por enfermedad general"),
             ("INC_LABORAL", "Incapacidad por accidente o enfermedad laboral"),
             ("LIC_MATERNIDAD", "Licencia de maternidad"), ("LIC_PATERNIDAD", "Licencia de paternidad"),
             ("LIC_LUTO", "Licencia de luto"), ("LIC_REMUNERADA", "Licencia o permiso remunerado"),
             ("LIC_NO_REMUNERADA", "Licencia no remunerada"), ("SUSPENSION", "Suspensión disciplinaria"),
             ("AUSENCIA", "Ausencia injustificada")]
    ESTADOS = [("SOLICITADA", "Solicitada"), ("APROBADA", "Aprobada"), ("RECHAZADA", "Rechazada"),
               ("EN_NOMINA", "Registrada en nómina")]
    empleado = models.ForeignKey("nomina.Empleado", on_delete=models.PROTECT, related_name="ausencias")
    tipo = models.CharField(max_length=18, choices=TIPOS)
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    sabado_habil = models.BooleanField("El sábado es día hábil en la empresa", default=False,
                                       help_text="Solo para vacaciones: define cuántos días hábiles se disfrutan.")
    es_prorroga = models.BooleanField("Es prórroga de una incapacidad anterior", default=False)
    dias_previos = models.PositiveSmallIntegerField(
        "Días de incapacidad ya acumulados", default=0,
        help_text="Si es prórroga: días de las incapacidades anteriores (define el 66,67 % o 50 %).")
    entidad = models.CharField("Entidad que reconoce (EPS / ARL)", max_length=80, blank=True)
    numero_soporte = models.CharField("Número de la incapacidad / resolución", max_length=40, blank=True)
    soporte = models.FileField(upload_to=ruta_talento, blank=True)
    observacion = models.CharField(max_length=250, blank=True)
    dias = models.DecimalField("Días calendario", max_digits=6, decimal_places=1, default=CERO, editable=False)
    dias_habiles = models.DecimalField(max_digits=6, decimal_places=1, default=CERO, editable=False)
    valor_empleador = models.DecimalField("Valor a cargo del empleador", max_digits=14, decimal_places=2,
                                          default=CERO, editable=False)
    valor_entidad = models.DecimalField("Valor a recobrar a EPS/ARL", max_digits=14, decimal_places=2,
                                        default=CERO, editable=False)
    recobrado = models.BooleanField("Ya recobrado a la EPS/ARL", default=False)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="SOLICITADA", editable=False)
    aprobada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     editable=False, related_name="+")
    novedades = models.ManyToManyField("nomina.Novedad", blank=True, editable=False, related_name="+")
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_inicio"]
        verbose_name = "situación administrativa"
        verbose_name_plural = "vacaciones, incapacidades y licencias"

    def __str__(self):
        return f"{self.get_tipo_display()} {self.empleado.tercero.nombre} {self.fecha_inicio:%d/%m/%Y}"

    def save(self, *args, **kwargs):
        from . import services
        services.calcular_ausencia(self)
        super().save(*args, **kwargs)

    @property
    def fecha_regreso(self):
        from .services import _habil
        d = self.fecha_fin + datetime.timedelta(days=1)
        while not _habil(d, self.sabado_habil):
            d += datetime.timedelta(days=1)
        return d


class ExamenMedico(models.Model):
    TIPOS = [("INGRESO", "Preocupacional / ingreso"), ("PERIODICO", "Periódico"), ("EGRESO", "Retiro / egreso"),
             ("REINTEGRO", "Post incapacidad / reintegro"), ("CAMBIO", "Cambio de ocupación")]
    CONCEPTOS = [("APTO", "Apto"), ("APTO_RESTRICCION", "Apto con restricciones"), ("NO_APTO", "No apto"),
                 ("APLAZADO", "Aplazado")]
    empleado = models.ForeignKey("nomina.Empleado", on_delete=models.CASCADE, related_name="examenes")
    tipo = models.CharField(max_length=10, choices=TIPOS)
    fecha = models.DateField()
    ips = models.CharField("IPS / médico", max_length=120, blank=True)
    concepto = models.CharField("Concepto de aptitud", max_length=16, choices=CONCEPTOS, default="APTO")
    restricciones = models.TextField("Restricciones y recomendaciones", blank=True)
    proximo = models.DateField("Próximo examen", null=True, blank=True)
    soporte = models.FileField("Certificado de aptitud", upload_to=ruta_talento, blank=True,
                               help_text="Solo el certificado de aptitud: la historia clínica la custodia la IPS.")

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "examen médico ocupacional"
        verbose_name_plural = "exámenes médicos ocupacionales"

    def __str__(self):
        return f"{self.get_tipo_display()} {self.empleado.tercero.nombre} {self.fecha:%d/%m/%Y}"


class EventoSST(models.Model):
    TIPOS = [("ACCIDENTE", "Accidente de trabajo"), ("INCIDENTE", "Incidente"),
             ("ENFERMEDAD", "Enfermedad laboral")]
    GRAVEDAD = [("LEVE", "Leve"), ("GRAVE", "Grave"), ("MORTAL", "Mortal")]
    empleado = models.ForeignKey("nomina.Empleado", on_delete=models.PROTECT, related_name="eventos_sst")
    tipo = models.CharField(max_length=10, choices=TIPOS, default="ACCIDENTE")
    gravedad = models.CharField(max_length=6, choices=GRAVEDAD, default="LEVE")
    fecha = models.DateTimeField("Fecha y hora del evento")
    lugar = models.CharField(max_length=200)
    descripcion = models.TextField("Descripción de lo ocurrido")
    parte_afectada = models.CharField("Parte del cuerpo afectada", max_length=120, blank=True)
    dias_incapacidad = models.PositiveSmallIntegerField(default=0)
    fecha_reporte_arl = models.DateField("Fecha de reporte a la ARL (FURAT)", null=True, blank=True,
                                         help_text="Plazo: 2 días hábiles después del evento.")
    fecha_investigacion = models.DateField("Fecha de la investigación", null=True, blank=True,
                                           help_text="Plazo: 15 días calendario (Resolución 1401 de 2007).")
    causas = models.TextField("Causas identificadas", blank=True)
    acciones = models.TextField("Acciones correctivas y preventivas", blank=True)
    soporte = models.FileField(upload_to=ruta_talento, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "evento de seguridad y salud en el trabajo"
        verbose_name_plural = "accidentes e incidentes de trabajo"

    def __str__(self):
        return f"{self.get_tipo_display()} {self.empleado.tercero.nombre} {timezone.localtime(self.fecha):%d/%m/%Y}"

    @property
    def vence_reporte(self):
        from core.utils import sumar_dias_habiles
        return sumar_dias_habiles(timezone.localtime(self.fecha).date(), 2)

    @property
    def vence_investigacion(self):
        return timezone.localtime(self.fecha).date() + datetime.timedelta(days=15)


class EntregaDotacion(models.Model):
    TIPOS = [("DOTACION", "Dotación de ley (calzado y vestido)"), ("EPP", "Elementos de protección personal"),
             ("HERRAMIENTA", "Herramienta o equipo")]
    empleado = models.ForeignKey("nomina.Empleado", on_delete=models.CASCADE, related_name="dotaciones")
    tipo = models.CharField(max_length=12, choices=TIPOS, default="DOTACION")
    fecha = models.DateField()
    elementos = models.TextField("Elementos entregados", help_text="Ej.: 2 camisas talla M, 1 par de botas 40.")
    valor = models.DecimalField(max_digits=14, decimal_places=2, default=CERO)
    soporte = models.FileField("Acta firmada", upload_to=ruta_talento, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "entrega de dotación o EPP"
        verbose_name_plural = "dotación y EPP"

    def __str__(self):
        return f"{self.get_tipo_display()} {self.empleado.tercero.nombre} {self.fecha:%d/%m/%Y}"


class Actividad(models.Model):
    """Plan institucional de capacitación, inducción, bienestar e incentivos y actividades del SG-SST."""

    TIPOS = [("CAPACITACION", "Capacitación"), ("INDUCCION", "Inducción"), ("REINDUCCION", "Reinducción"),
             ("BIENESTAR", "Bienestar e incentivos"), ("SST", "Seguridad y salud en el trabajo")]
    ESTADOS = [("PROGRAMADA", "Programada"), ("REALIZADA", "Realizada"), ("CANCELADA", "Cancelada")]
    tipo = models.CharField(max_length=12, choices=TIPOS, default="CAPACITACION")
    nombre = models.CharField("Tema o actividad", max_length=200)
    descripcion = models.TextField(blank=True)
    fecha = models.DateField()
    horas = models.DecimalField("Intensidad (horas)", max_digits=6, decimal_places=1, default=CERO)
    responsable = models.CharField("Responsable / entidad que la dicta", max_length=150, blank=True)
    lugar = models.CharField(max_length=150, blank=True)
    costo = models.DecimalField(max_digits=14, decimal_places=2, default=CERO)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="PROGRAMADA")

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "actividad de capacitación o bienestar"
        verbose_name_plural = "capacitación y bienestar"

    def __str__(self):
        return f"{self.nombre} ({self.fecha:%d/%m/%Y})"


class Participacion(models.Model):
    actividad = models.ForeignKey(Actividad, on_delete=models.CASCADE, related_name="participaciones")
    empleado = models.ForeignKey("nomina.Empleado", on_delete=models.CASCADE, related_name="participaciones")
    asistio = models.BooleanField("Asistió", default=True)
    calificacion = models.DecimalField("Evaluación / nota", max_digits=5, decimal_places=1, null=True, blank=True)
    observacion = models.CharField(max_length=200, blank=True)

    class Meta:
        unique_together = [("actividad", "empleado")]
        ordering = ["-actividad__fecha", "empleado__tercero__nombre"]
        verbose_name = "participante"
        verbose_name_plural = "participantes en actividades"

    def __str__(self):
        return f"{self.empleado.tercero.nombre} en {self.actividad.nombre}"


class Evaluacion(models.Model):
    """Evaluación del desempeño: compromisos laborales (85 %) y competencias comportamentales (15 %)."""

    TIPOS = [("PRUEBA", "Periodo de prueba"), ("PARCIAL", "Parcial semestral"), ("ANUAL", "Anual / definitiva"),
             ("EXTRAORDINARIA", "Extraordinaria")]
    empleado = models.ForeignKey("nomina.Empleado", on_delete=models.CASCADE, related_name="evaluaciones")
    tipo = models.CharField(max_length=14, choices=TIPOS, default="ANUAL")
    periodo = models.CharField("Periodo evaluado", max_length=30, help_text="Ej.: 2026, 2026-1.")
    fecha = models.DateField()
    evaluador = models.CharField(max_length=150)
    compromisos = models.DecimalField("Compromisos laborales (0 a 100)", max_digits=5, decimal_places=2)
    competencias = models.DecimalField("Competencias comportamentales (0 a 100)", max_digits=5, decimal_places=2)
    peso_compromisos = models.DecimalField("Peso de los compromisos (%)", max_digits=5, decimal_places=2,
                                           default=Decimal("85"))
    fortalezas = models.TextField(blank=True)
    aspectos_mejorar = models.TextField("Aspectos por mejorar", blank=True)
    plan_mejoramiento = models.TextField("Plan de mejoramiento individual", blank=True)
    soporte = models.FileField(upload_to=ruta_talento, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "evaluación del desempeño"
        verbose_name_plural = "evaluaciones del desempeño"

    def __str__(self):
        return f"Evaluación {self.periodo} {self.empleado.tercero.nombre}"

    @property
    def calificacion(self):
        p = self.peso_compromisos / 100
        return (self.compromisos * p + self.competencias * (1 - p)).quantize(Decimal("0.01"))

    @property
    def nivel(self):
        c = self.calificacion
        if c >= 90:
            return "Sobresaliente"
        if c > 65:
            return "Satisfactorio"
        return "No satisfactorio"


class ProcesoDisciplinario(models.Model):
    FALTAS = [("LEVE", "Leve"), ("GRAVE", "Grave"), ("GRAVISIMA", "Gravísima")]
    ESTADOS = [("QUEJA", "Queja o informe recibido"), ("INDAGACION", "Indagación / investigación"),
               ("DESCARGOS", "Citado a descargos"), ("DECISION", "Pendiente de decisión"),
               ("ARCHIVADO", "Archivado"), ("SANCIONADO", "Sancionado")]
    SANCIONES = [("NINGUNA", "Ninguna"), ("LLAMADO", "Llamado de atención escrito"), ("MULTA", "Multa"),
                 ("SUSPENSION", "Suspensión"), ("TERMINACION", "Terminación del contrato / destitución")]
    empleado = models.ForeignKey("nomina.Empleado", on_delete=models.PROTECT, related_name="procesos")
    numero = models.CharField("Número / radicado", max_length=40, blank=True)
    fecha_hechos = models.DateField()
    fecha_apertura = models.DateField()
    hechos = models.TextField("Hechos y falta presunta")
    tipo_falta = models.CharField(max_length=10, choices=FALTAS, default="LEVE")
    estado = models.CharField(max_length=11, choices=ESTADOS, default="QUEJA")
    fecha_descargos = models.DateField(null=True, blank=True)
    descargos = models.TextField("Versión del trabajador (descargos)", blank=True)
    decision = models.TextField(blank=True)
    sancion = models.CharField(max_length=12, choices=SANCIONES, default="NINGUNA")
    dias_suspension = models.PositiveSmallIntegerField(default=0)
    soporte = models.FileField(upload_to=ruta_talento, blank=True)

    class Meta:
        ordering = ["-fecha_apertura"]
        verbose_name = "proceso disciplinario"
        verbose_name_plural = "procesos disciplinarios"

    def __str__(self):
        return f"Proceso {self.numero or self.pk} {self.empleado.tercero.nombre}"
