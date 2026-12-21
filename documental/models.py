"""Gestión documental (Ley 594 de 2000, Decreto 1080 de 2015, Acuerdos AGN 060 de 2001 —comunicaciones
oficiales—, 004 de 2019 —TRD/TVD—, 002 de 2014 —expedientes— y 042 de 2002 —archivos de gestión y FUID—;
Ley 1755 de 2015 para términos de respuesta y Ley 1712 de 2014 de transparencia)."""
import hashlib

from django.conf import settings
from django.db import models
from django.utils import timezone

from core.models import Consecutivo, Dependencia


def anio_actual():
    return timezone.localdate().year


class Serie(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=200)

    class Meta:
        ordering = ["codigo"]
        verbose_name = "serie documental"
        verbose_name_plural = "series documentales"

    def __str__(self):
        return f"{self.codigo} {self.nombre}"


class Subserie(models.Model):
    serie = models.ForeignKey(Serie, on_delete=models.PROTECT, related_name="subseries")
    codigo = models.CharField(max_length=20)
    nombre = models.CharField(max_length=200)

    class Meta:
        unique_together = [("serie", "codigo")]
        ordering = ["serie__codigo", "codigo"]
        verbose_name = "subserie documental"
        verbose_name_plural = "subseries documentales"

    def __str__(self):
        return f"{self.serie.codigo}.{self.codigo} {self.nombre}"


class RetencionDocumental(models.Model):
    """Fila de la Tabla de Retención Documental (TRD) de una dependencia."""

    DISPOSICION = [("CT", "Conservación total"), ("E", "Eliminación"), ("S", "Selección"),
                   ("MD", "Microfilmación / digitalización")]
    SOPORTES = [("F", "Físico"), ("E", "Electrónico"), ("H", "Híbrido")]
    dependencia = models.ForeignKey(Dependencia, on_delete=models.PROTECT, related_name="trd")
    subserie = models.ForeignKey(Subserie, on_delete=models.PROTECT)
    tipos_documentales = models.TextField("Tipos documentales", help_text="Uno por línea, en orden de producción.")
    anios_gestion = models.PositiveSmallIntegerField("Retención archivo de gestión (años)", default=2)
    anios_central = models.PositiveSmallIntegerField("Retención archivo central (años)", default=8)
    disposicion = models.CharField("Disposición final", max_length=2, choices=DISPOSICION, default="CT")
    soporte = models.CharField(max_length=1, choices=SOPORTES, default="H")
    procedimiento = models.TextField(blank=True)
    acto_aprobacion = models.CharField("Acto de aprobación / convalidación", max_length=150, blank=True)

    class Meta:
        unique_together = [("dependencia", "subserie")]
        ordering = ["dependencia__codigo", "subserie__serie__codigo", "subserie__codigo"]
        verbose_name = "tabla de retención documental (TRD)"
        verbose_name_plural = "tablas de retención documental (TRD)"

    def __str__(self):
        return f"{self.dependencia.codigo} {self.subserie}"

    def tipos(self):
        return [t.strip() for t in self.tipos_documentales.splitlines() if t.strip()]


class Expediente(models.Model):
    ESTADOS = [("ABIERTO", "Abierto (archivo de gestión)"), ("CERRADO", "Cerrado (archivo de gestión)"),
               ("CENTRAL", "Transferido al archivo central"), ("HISTORICO", "Transferido al archivo histórico"),
               ("ELIMINADO", "Eliminado (con acta)")]
    codigo = models.CharField(max_length=60, unique=True, editable=False)
    nombre = models.CharField("Nombre del expediente", max_length=255)
    dependencia = models.ForeignKey(Dependencia, on_delete=models.PROTECT, related_name="expedientes")
    subserie = models.ForeignKey(Subserie, on_delete=models.PROTECT)
    anio = models.PositiveIntegerField("Año", default=anio_actual)
    fecha_apertura = models.DateField(default=timezone.localdate)
    fecha_cierre = models.DateField(null=True, blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="ABIERTO")
    soporte = models.CharField(max_length=1, choices=RetencionDocumental.SOPORTES, default="H")
    caja = models.CharField(max_length=20, blank=True)
    carpeta = models.CharField(max_length=20, blank=True)
    ubicacion = models.CharField("Ubicación topográfica", max_length=100, blank=True,
                                 help_text="Estante / bandeja / entrepaño.")
    tercero = models.CharField("Persona o asunto relacionado", max_length=200, blank=True)
    suscriptor = models.ForeignKey("suscriptores.Suscriptor", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="expedientes")
    palabras_clave = models.CharField(max_length=255, blank=True)
    observacion = models.TextField(blank=True)

    class Meta:
        ordering = ["-anio", "codigo"]
        verbose_name = "expediente"
        verbose_name_plural = "expedientes"

    def __str__(self):
        return f"{self.codigo} {self.nombre}"

    def save(self, *args, **kwargs):
        if not self.codigo:
            base = f"{self.dependencia.codigo}-{self.subserie.serie.codigo}.{self.subserie.codigo}-{self.anio}"
            self.codigo = Consecutivo.siguiente(f"EXP_{base}", base, 4)
        super().save(*args, **kwargs)

    @property
    def folios(self):
        return sum(d.folios for d in self.documentos.all())

    @property
    def trd(self):
        return RetencionDocumental.objects.filter(dependencia=self.dependencia, subserie=self.subserie).first()


def ruta_documento(instance, filename):
    return f"documental/{timezone.localdate():%Y/%m}/{filename}"


class Documento(models.Model):
    expediente = models.ForeignKey(Expediente, on_delete=models.PROTECT, related_name="documentos")
    orden = models.PositiveIntegerField(default=0)
    tipo_documental = models.CharField(max_length=150)
    asunto = models.CharField(max_length=255)
    fecha = models.DateField(default=timezone.localdate)
    folios = models.PositiveIntegerField(default=1)
    archivo = models.FileField(upload_to=ruta_documento, blank=True)
    huella = models.CharField("Huella SHA-256", max_length=64, blank=True, editable=False)
    tamano = models.PositiveIntegerField("Tamaño (bytes)", default=0, editable=False)
    radicado = models.ForeignKey("Radicado", on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="documentos")
    agregado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                     editable=False)
    agregado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["expediente", "orden", "id"]
        verbose_name = "documento"
        verbose_name_plural = "documentos"

    def __str__(self):
        return f"{self.tipo_documental}: {self.asunto}"

    def save(self, *args, **kwargs):
        if self.archivo and not self.huella:
            h = hashlib.sha256()
            self.archivo.open("rb")
            for bloque in self.archivo.chunks():
                h.update(bloque)
            self.huella, self.tamano = h.hexdigest(), self.archivo.size
            self.archivo.seek(0)
        if not self.orden:
            ultimo = Documento.objects.filter(expediente=self.expediente).aggregate(m=models.Max("orden"))["m"] or 0
            self.orden = ultimo + 1
        super().save(*args, **kwargs)


class TipoTramite(models.Model):
    nombre = models.CharField(max_length=120, unique=True)
    dias_habiles = models.PositiveSmallIntegerField("Plazo de respuesta (días hábiles)", default=15)
    norma = models.CharField(max_length=150, blank=True)
    requiere_respuesta = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "tipo de trámite"
        verbose_name_plural = "tipos de trámite (términos)"

    def __str__(self):
        return f"{self.nombre} ({self.dias_habiles} días)" if self.requiere_respuesta else self.nombre


class Radicado(models.Model):
    """Comunicación oficial recibida, enviada o interna (ventanilla única de correspondencia)."""

    TIPOS = [("E", "Entrada (recibida)"), ("S", "Salida (enviada)"), ("I", "Interna")]
    MEDIOS = [("VENTANILLA", "Ventanilla / personal"), ("CORREO", "Correo certificado"),
              ("EMAIL", "Correo electrónico"), ("WEB", "Página web / formulario"), ("TELEFONO", "Teléfono"),
              ("REDES", "Redes sociales")]
    ESTADOS = [("RADICADO", "Radicado"), ("ASIGNADO", "Asignado"), ("EN_TRAMITE", "En trámite"),
               ("RESPONDIDO", "Respondido"), ("ARCHIVADO", "Archivado"), ("ANULADO", "Anulado")]
    tipo = models.CharField(max_length=1, choices=TIPOS, default="E")
    numero = models.CharField("Número de radicado", max_length=30, unique=True, editable=False)
    fecha = models.DateTimeField("Fecha y hora de radicación", default=timezone.now, editable=False)
    medio = models.CharField(max_length=12, choices=MEDIOS, default="VENTANILLA")
    remitente = models.CharField("Remitente", max_length=200, help_text="Quien envía (en salidas: la empresa / dependencia).")
    identificacion = models.CharField("Documento / NIT", max_length=30, blank=True)
    direccion = models.CharField("Dirección / correo de respuesta", max_length=200, blank=True)
    destinatario = models.CharField(max_length=200, blank=True)
    dependencia = models.ForeignKey(Dependencia, on_delete=models.PROTECT, related_name="radicados",
                                    verbose_name="Dependencia responsable")
    responsable = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="radicados_asignados")
    asunto = models.CharField(max_length=255)
    tramite = models.ForeignKey(TipoTramite, on_delete=models.PROTECT, null=True, blank=True,
                                verbose_name="Tipo de trámite")
    folios = models.PositiveIntegerField(default=1)
    anexos = models.CharField(max_length=200, blank=True)
    archivo = models.FileField("Documento digitalizado", upload_to=ruta_documento, blank=True)
    vencimiento = models.DateField(null=True, blank=True, editable=False)
    estado = models.CharField(max_length=12, choices=ESTADOS, default="RADICADO")
    respuesta = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="responde_a",
                                  verbose_name="Radicado de respuesta")
    fecha_respuesta = models.DateField(null=True, blank=True)
    expediente = models.ForeignKey(Expediente, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="radicados")
    suscriptor = models.ForeignKey("suscriptores.Suscriptor", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="radicados")
    pqr = models.ForeignKey("pqr.PQR", on_delete=models.SET_NULL, null=True, blank=True, related_name="radicados")
    radicado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                     editable=False, related_name="+")
    observacion = models.TextField(blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "radicado"
        verbose_name_plural = "radicados (correspondencia)"

    def __str__(self):
        return f"{self.numero} {self.asunto}"

    def save(self, *args, **kwargs):
        from core.utils import sumar_dias_habiles

        if not self.numero:
            anio = timezone.localdate().year
            self.numero = Consecutivo.siguiente(f"RAD_{self.tipo}_{anio}", f"{anio}-{self.tipo}", 6)
        if self.tramite and self.tramite.requiere_respuesta and self.tipo == "E" and not self.vencimiento:
            self.vencimiento = sumar_dias_habiles(timezone.localtime(self.fecha).date(), self.tramite.dias_habiles)
        super().save(*args, **kwargs)

    @property
    def dias_restantes(self):
        from core.utils import dias_habiles_entre
        if not self.vencimiento or self.estado in ("RESPONDIDO", "ARCHIVADO", "ANULADO"):
            return None
        hoy = timezone.localdate()
        return dias_habiles_entre(hoy, self.vencimiento) if self.vencimiento >= hoy else -dias_habiles_entre(
            self.vencimiento, hoy)


class Prestamo(models.Model):
    ESTADOS = [("PRESTADO", "Prestado"), ("DEVUELTO", "Devuelto")]
    expediente = models.ForeignKey(Expediente, on_delete=models.PROTECT, related_name="prestamos")
    solicitante = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    fecha = models.DateField(default=timezone.localdate)
    devolver_el = models.DateField("Devolver el")
    devuelto_el = models.DateField(null=True, blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="PRESTADO")
    observacion = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "préstamo documental"
        verbose_name_plural = "préstamos documentales"


class Transferencia(models.Model):
    TIPOS = [("PRIMARIA", "Primaria (gestión → central)"), ("SECUNDARIA", "Secundaria (central → histórico)"),
             ("ELIMINACION", "Eliminación documental")]
    ESTADOS = [("PREPARACION", "En preparación"), ("ENTREGADA", "Entregada / ejecutada")]
    tipo = models.CharField(max_length=12, choices=TIPOS)
    numero = models.CharField(max_length=30, editable=False, blank=True)
    dependencia = models.ForeignKey(Dependencia, on_delete=models.PROTECT)
    fecha = models.DateField(default=timezone.localdate)
    expedientes = models.ManyToManyField(Expediente, related_name="transferencias")
    estado = models.CharField(max_length=12, choices=ESTADOS, default="PREPARACION")
    acta = models.CharField("Acta / aprobación del comité", max_length=120, blank=True)
    observacion = models.TextField(blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "transferencia documental"
        verbose_name_plural = "transferencias y eliminaciones"

    def __str__(self):
        return f"{self.get_tipo_display()} {self.numero or ''} {self.dependencia}"
