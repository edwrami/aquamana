from django.db import models


class Cambio(models.Model):
    """Registro de cambios locales pendientes de enviar a la nube. Lo llenan disparadores de la base de datos."""

    tabla = models.CharField(max_length=100)
    registro = models.CharField(max_length=64, db_column="registro")
    accion = models.CharField(max_length=1)  # U = insertado/actualizado, D = borrado
    creado = models.DateTimeField(auto_now_add=True)
    intentos = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)

    class Meta:
        db_table = "sincronizacion_cambio"
        ordering = ["id"]
        verbose_name = "cambio pendiente"
        verbose_name_plural = "cambios pendientes de sincronizar"

    def __str__(self):
        return f"{self.accion} {self.tabla}#{self.registro}"


class Estado(models.Model):
    clave = models.CharField(max_length=50, unique=True)
    valor = models.TextField(blank=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "estado de sincronización"

    @classmethod
    def poner(cls, clave, valor):
        cls.objects.update_or_create(clave=clave, defaults={"valor": str(valor)})

    @classmethod
    def leer(cls, clave, defecto=""):
        e = cls.objects.filter(clave=clave).first()
        return e.valor if e else defecto


class Conflicto(models.Model):
    fecha = models.DateTimeField(auto_now_add=True)
    tabla = models.CharField(max_length=100)
    registro = models.CharField(max_length=64)
    ganador = models.CharField(max_length=5)
    detalle = models.CharField(max_length=255)
    revisado = models.BooleanField(default=False)

    class Meta:
        db_table = "sincronizacion_conflicto"
        ordering = ["-fecha"]
        verbose_name = "conflicto de sincronización"
        verbose_name_plural = "conflictos de sincronización"
