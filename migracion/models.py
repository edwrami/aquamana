from django.conf import settings
from django.db import models


class LoteMigracion(models.Model):
    """Varios archivos u hojas que se migran juntos: la migración total o la de una dependencia."""

    ESTADOS = [("CARGADO", "Archivos cargados"), ("VALIDADO", "Validado sin errores"), ("CON_ERRORES", "Con errores"),
               ("IMPORTADO", "Importado"), ("PARCIAL", "Importado en parte")]
    fecha = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    dependencia = models.ForeignKey("core.Dependencia", on_delete=models.SET_NULL, null=True, blank=True,
                                    help_text="Vacía = migración total de la entidad.")
    nombre = models.CharField(max_length=150)
    actualizar = models.BooleanField("Actualizar lo que ya existe", default=True)
    estado = models.CharField(max_length=12, choices=ESTADOS, default="CARGADO")

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "lote de migración"
        verbose_name_plural = "lotes de migración"

    def __str__(self):
        return self.nombre


class Migracion(models.Model):
    ESTADOS = [("CARGADO", "Archivo cargado"), ("VALIDADO", "Validado sin errores"), ("CON_ERRORES", "Con errores"),
               ("IMPORTADO", "Importado")]
    fecha = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    entidad = models.CharField(max_length=30)
    archivo = models.FileField(upload_to="migracion/%Y/%m/")
    nombre_archivo = models.CharField(max_length=255)
    huella = models.CharField("SHA-256 del archivo original", max_length=64)
    hoja = models.CharField(max_length=100, blank=True)
    columnas = models.JSONField(default=list)
    mapeo = models.JSONField(default=dict, blank=True)
    filas = models.PositiveIntegerField(default=0)
    creados = models.PositiveIntegerField(default=0)
    actualizados = models.PositiveIntegerField(default=0)
    errores = models.PositiveIntegerField(default=0)
    estado = models.CharField(max_length=12, choices=ESTADOS, default="CARGADO")
    lote = models.ForeignKey(LoteMigracion, on_delete=models.CASCADE, null=True, blank=True, related_name="partes")
    dependencia = models.ForeignKey("core.Dependencia", on_delete=models.SET_NULL, null=True, blank=True,
                                    help_text="Dependencia que hizo la carga (vacía = migración total).")
    actualizar = models.BooleanField("Actualizar lo que ya existe", default=True,
                                     help_text="Si se desmarca, lo que ya existe en SIAA (cargado por otra dependencia) no se modifica.")
    confianza = models.PositiveSmallIntegerField("Seguridad del reconocimiento (%)", default=100)
    detectada = models.BooleanField("Tipo reconocido automáticamente", default=False)
    descartadas = models.PositiveIntegerField("Filas descartadas (totales, títulos repetidos)", default=0)
    fila_titulos = models.PositiveIntegerField(default=1)
    sin_cambios = models.PositiveIntegerField("Ya existían y no se modificaron", default=0)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "migración de datos"
        verbose_name_plural = "migraciones de datos"

    def __str__(self):
        return f"{self.fecha:%Y-%m-%d %H:%M} {self.entidad} {self.nombre_archivo}"


class FilaMigracion(models.Model):
    """Cada fila del archivo original se guarda completa (todas sus columnas), aunque no se haya usado."""

    migracion = models.ForeignKey(Migracion, on_delete=models.CASCADE, related_name="filas_origen")
    numero = models.PositiveIntegerField()
    datos = models.JSONField()
    estado = models.CharField(max_length=12, default="PENDIENTE")
    error = models.TextField(blank=True)
    objeto = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["migracion", "numero"]
