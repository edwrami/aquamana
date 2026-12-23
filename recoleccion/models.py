"""Recolección: lo mismo que la app «Recolectores Aquamaná», dentro de SIAA.

- Ciudadanos: se registran con su documento, ven los camiones en el mapa en tiempo real, reciben avisos cuando el
  camión está cerca (120, 80, 40 y 20 m), ven las novedades y dejan comentarios.
- Conductores: transmiten la ubicación del camión desde el celular.
- Empleados de campo: transmiten su ubicación cada 10 segundos.
- El administrador maneja vehículos, usuarios, novedades (con aviso a todos), comentarios e historial de recorridos.

Los usuarios son los de Django (usuario = número de documento) con un perfil de recolección. Un usuario que solo
tiene perfil de recolección (sin roles de SIAA) únicamente puede entrar a /recoleccion/.
"""
from django.conf import settings
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone


class PerfilRecoleccion(models.Model):
    TIPOS = [("CIUDADANO", "Ciudadano"), ("CONDUCTOR", "Conductor"), ("EMPLEADO", "Empleado de campo")]
    CARGOS = [("CONDUCTOR", "Conductor"), ("OPERADOR", "Operador"), ("SUPERVISOR", "Supervisor"),
              ("ADMINISTRATIVO", "Administrativo"), ("OTRO", "Otro")]
    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recoleccion")
    tipo = models.CharField(max_length=10, choices=TIPOS, default="CIUDADANO")
    documento = models.CharField("Número de documento", max_length=20, unique=True)
    direccion = models.CharField("Dirección", max_length=255, blank=True)
    barrio = models.CharField(max_length=100, blank=True)
    municipio = models.CharField(max_length=100, blank=True)
    telefono = models.CharField("Teléfono", max_length=20, blank=True)
    cargo = models.CharField(max_length=15, choices=CARGOS, blank=True, help_text="Solo empleados de campo.")
    empleado = models.ForeignKey("nomina.Empleado", on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="+", verbose_name="Empleado de nómina",
                                 help_text="Opcional: une al empleado de campo con su ficha de talento humano.")
    fecha_contratacion = models.DateField(null=True, blank=True)
    rastrear = models.BooleanField("Rastrear ubicación (empleado de campo)", default=True)
    suscriptores = models.ManyToManyField("suscriptores.Suscriptor", blank=True, related_name="perfiles_app",
                                          verbose_name="Cuentas de servicios vinculadas",
                                          help_text="Las cuentas de acueducto, alcantarillado y aseo que ve en la app.")
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["usuario__first_name", "usuario__last_name"]
        verbose_name = "usuario de recolección"
        verbose_name_plural = "usuarios de recolección"

    def __str__(self):
        return f"{self.documento} - {self.nombre}"

    @property
    def nombre(self):
        return self.usuario.get_full_name() or self.usuario.username

    @property
    def es_conductor(self):
        return self.tipo == "CONDUCTOR"

    @property
    def es_empleado(self):
        return self.tipo == "EMPLEADO"


class Vehiculo(models.Model):
    placa = models.CharField(max_length=10, unique=True)
    marca = models.CharField(max_length=50)
    modelo = models.CharField(max_length=50)
    capacidad = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    conductor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="vehiculos_recoleccion",
                                  limit_choices_to={"recoleccion__tipo": "CONDUCTOR"})
    activo = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["placa"]
        verbose_name = "vehículo recolector"
        verbose_name_plural = "vehículos recolectores"

    def __str__(self):
        return f"{self.placa} - {self.marca} {self.modelo}"


class UbicacionVehiculo(models.Model):
    vehiculo = models.ForeignKey(Vehiculo, on_delete=models.CASCADE, related_name="historial")
    latitud = models.FloatField()
    longitud = models.FloatField()
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)  # hora real del GPS

    class Meta:
        ordering = ["-timestamp"]
        indexes = [models.Index(fields=["vehiculo", "-timestamp"])]
        verbose_name = "ubicación de vehículo"
        verbose_name_plural = "historial de ubicaciones de vehículos"

    def __str__(self):
        return f"{self.vehiculo.placa} - {self.timestamp}"


class UbicacionEmpleado(models.Model):
    perfil = models.ForeignKey(PerfilRecoleccion, on_delete=models.CASCADE, related_name="ubicaciones")
    latitud = models.FloatField()
    longitud = models.FloatField()
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)  # hora real del GPS

    class Meta:
        ordering = ["-timestamp"]
        indexes = [models.Index(fields=["perfil", "-timestamp"])]
        verbose_name = "ubicación de empleado"
        verbose_name_plural = "historial de ubicaciones de empleados"


class TokenMovil(models.Model):
    """Sesión de la app Android de conductores y empleados (se guarda solo el resumen SHA-256 del token)."""

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tokens_movil")
    resumen = models.CharField(max_length=64, unique=True)
    dispositivo = models.CharField(max_length=120, blank=True)
    equipo = models.CharField("Identificador del teléfono", max_length=64, blank=True, db_index=True)
    creado = models.DateTimeField(auto_now_add=True)
    ultimo_uso = models.DateTimeField(null=True, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["-creado"]
        verbose_name = "sesión de la app de conductores"
        verbose_name_plural = "sesiones de la app de conductores"


class UbicacionCiudadano(models.Model):
    """Última posición del ciudadano (solo para los avisos de cercanía; no se sincroniza con la nube)."""

    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    latitud = models.FloatField()
    longitud = models.FloatField()
    timestamp = models.DateTimeField(auto_now=True)


class SuscripcionPush(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="suscripciones_push")
    endpoint = models.CharField(max_length=600, unique=True)
    p256dh = models.TextField()
    auth = models.TextField()
    activo = models.BooleanField(default=True)
    user_agent = models.CharField(max_length=255, blank=True, default="")
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-actualizado"]
        verbose_name = "suscripción a notificaciones"
        verbose_name_plural = "suscripciones a notificaciones"


class Novedad(models.Model):
    titulo = models.CharField("Título", max_length=200)
    mensaje = models.TextField()
    imagen = models.FileField(upload_to="recoleccion/novedades/%Y/", blank=True)
    imagen_url = models.URLField("Imagen (dirección web)", blank=True, default="",
                                 help_text="Opcional, en lugar de subir la imagen.")
    activo = models.BooleanField("Publicada", default=True)
    notificar = models.BooleanField("Enviar aviso a los celulares al crearla", default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_creacion"]
        verbose_name = "novedad del servicio"
        verbose_name_plural = "novedades del servicio"

    def __str__(self):
        return self.titulo


class Comentario(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comentarios_recoleccion")
    mensaje = models.TextField()
    calificacion = models.PositiveSmallIntegerField(choices=[(i, "⭐" * i) for i in range(1, 6)], null=True, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_creacion"]
        verbose_name = "comentario de ciudadano"
        verbose_name_plural = "comentarios y calificaciones"

    def __str__(self):
        return f"{self.usuario.get_full_name()} - {self.fecha_creacion:%d/%m/%Y}"


class RutaRecoleccion(models.Model):
    """Horario programado de recolección por barrios (lo ven los usuarios en la app)."""

    RESIDUOS = [("ORDINARIOS", "Residuos ordinarios"), ("APROVECHABLES", "Reciclables / aprovechables"),
                ("ORGANICOS", "Orgánicos"), ("ESPECIALES", "Especiales / escombros"), ("BARRIDO", "Barrido de calles")]
    DIAS = [("lunes", "Lunes"), ("martes", "Martes"), ("miercoles", "Miércoles"), ("jueves", "Jueves"),
            ("viernes", "Viernes"), ("sabado", "Sábado"), ("domingo", "Domingo")]
    nombre = models.CharField("Nombre de la ruta", max_length=120)
    residuo = models.CharField("Tipo de recolección", max_length=14, choices=RESIDUOS, default="ORDINARIOS")
    vehiculo = models.ForeignKey(Vehiculo, on_delete=models.SET_NULL, null=True, blank=True, related_name="rutas")
    barrios = models.ManyToManyField("suscriptores.Barrio", blank=True, related_name="rutas_recoleccion",
                                     help_text="Barrios por donde pasa (los usuarios ven su barrio resaltado).")
    sectores = models.CharField("Otros sectores / veredas", max_length=255, blank=True)
    lunes = models.BooleanField(default=False)
    martes = models.BooleanField(default=False)
    miercoles = models.BooleanField("Miércoles", default=False)
    jueves = models.BooleanField(default=False)
    viernes = models.BooleanField(default=False)
    sabado = models.BooleanField("Sábado", default=False)
    domingo = models.BooleanField(default=False)
    hora_inicio = models.TimeField("Hora aproximada de inicio")
    hora_fin = models.TimeField("Hora aproximada de fin")
    indicaciones = models.TextField(blank=True, help_text="Ej.: saque la basura media hora antes, en bolsas cerradas.")
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "horario de recolección"
        verbose_name_plural = "horarios de recolección"

    def __str__(self):
        return self.nombre

    def dias(self):
        return [n for c, n in self.DIAS if getattr(self, c)]

    @property
    def dias_texto(self):
        return ", ".join(self.dias())

    def pasa(self, fecha):
        return getattr(self, self.DIAS[fecha.weekday()][0])


class SolicitudApp(models.Model):
    """PQR radicada desde la app: quién la hizo y su adjunto."""

    pqr = models.OneToOneField("pqr.PQR", on_delete=models.CASCADE, related_name="solicitud_app")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="pqrs_app")
    adjunto = models.FileField("Foto o documento", upload_to="recoleccion/pqr/%Y/", blank=True)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "PQR radicada desde la app"
        verbose_name_plural = "PQR radicadas desde la app"


class Notificacion(models.Model):
    """Bandeja de avisos del usuario en la app (facturas, respuestas de PQR, novedades)."""

    TIPOS = [("FACTURA", "Factura"), ("PQR", "PQR"), ("NOVEDAD", "Novedad"), ("AVISO", "Aviso")]
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notificaciones_app")
    tipo = models.CharField(max_length=8, choices=TIPOS, default="AVISO")
    titulo = models.CharField(max_length=200)
    mensaje = models.CharField(max_length=500, blank=True)
    url = models.CharField(max_length=200, blank=True)
    leida = models.BooleanField(default=False)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "aviso en la app"
        verbose_name_plural = "avisos en la app"


@receiver(post_save, sender=Novedad)
def avisar_novedad(sender, instance, created, **kwargs):
    if created and instance.activo and instance.notificar:
        from . import push
        push.avisar_novedad(instance)

