from django.conf import settings
from django.db import models
from django.utils import timezone


class PQR(models.Model):
    TIPOS = [("PETICION", "Petición"), ("QUEJA", "Queja"), ("RECLAMO", "Reclamo"),
             ("RECURSO_REPOSICION", "Recurso de reposición"), ("RECURSO_APELACION", "Recurso de reposición y apelación"),
             ("SUGERENCIA", "Sugerencia"), ("DENUNCIA", "Denuncia / reporte de daño")]
    MEDIOS = [("PRESENCIAL", "Presencial"), ("TELEFONICO", "Telefónico"), ("ESCRITO", "Escrito"),
              ("CORREO", "Correo electrónico"), ("WEB", "Página web / app")]
    CAUSALES = [
        ("ALTO_CONSUMO", "Inconformidad por alto consumo"), ("COBRO_NO_PRESTADO", "Cobro de servicios no prestados"),
        ("ESTRATO", "Inconformidad con el estrato / uso"), ("TARIFA", "Tarifa cobrada"),
        ("CALIDAD_AGUA", "Calidad del agua"), ("CONTINUIDAD", "Falta de continuidad del servicio"),
        ("PRESION", "Baja presión"), ("DANO_RED", "Daño en red / fuga"),
        ("ALCANTARILLADO", "Rebose / obstrucción de alcantarillado"), ("MEDIDOR", "Medidor"),
        ("SUSPENSION", "Suspensión / corte / reconexión"), ("ACOMETIDA", "Solicitud de acometida / matrícula"),
        ("CAMBIO_DATOS", "Cambio de datos del suscriptor"), ("OTRO", "Otro"),
    ]
    ESTADOS = [("RADICADA", "Radicada"), ("EN_TRAMITE", "En trámite"), ("RESPONDIDA", "Respondida"),
               ("CERRADA", "Cerrada")]
    DECISIONES = [("FAVORABLE", "Favorable al usuario"), ("PARCIAL", "Parcialmente favorable"),
                  ("DESFAVORABLE", "Desfavorable"), ("TRASLADO", "Traslado por competencia"),
                  ("INFORMATIVA", "Informativa")]

    radicado = models.CharField(max_length=30, unique=True, editable=False)
    tipo = models.CharField(max_length=20, choices=TIPOS, default="PETICION")
    causal = models.CharField(max_length=20, choices=CAUSALES, default="OTRO")
    medio = models.CharField("Medio de recepción", max_length=12, choices=MEDIOS, default="PRESENCIAL")
    suscriptor = models.ForeignKey("suscriptores.Suscriptor", on_delete=models.PROTECT, null=True, blank=True,
                                   related_name="pqrs")
    factura = models.ForeignKey("facturacion.Factura", on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="pqrs", help_text="Factura reclamada (si aplica).")
    nombre_solicitante = models.CharField("Nombre del solicitante", max_length=200)
    documento_solicitante = models.CharField("Documento", max_length=30, blank=True)
    telefono = models.CharField("Teléfono", max_length=50, blank=True)
    email = models.EmailField("Correo", blank=True)
    direccion = models.CharField("Dirección de notificación", max_length=200, blank=True)
    descripcion = models.TextField("Descripción de la solicitud")
    fecha_radicacion = models.DateTimeField("Fecha de radicación", default=timezone.now)
    fecha_vencimiento = models.DateField("Fecha límite de respuesta", editable=False)
    estado = models.CharField(max_length=12, choices=ESTADOS, default="RADICADA")
    responsable = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="pqrs_asignadas")
    respuesta = models.TextField(blank=True)
    decision = models.CharField("Decisión", max_length=15, choices=DECISIONES, blank=True)
    fecha_respuesta = models.DateTimeField("Fecha de respuesta", null=True, blank=True)
    fecha_notificacion = models.DateField("Fecha de notificación", null=True, blank=True)
    radicado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="+", editable=False)

    class Meta:
        ordering = ["-fecha_radicacion"]
        verbose_name = "PQR"
        verbose_name_plural = "PQR"

    def __str__(self):
        return f"{self.radicado} - {self.get_tipo_display()}"

    def save(self, *args, **kwargs):
        from core.models import Consecutivo, Empresa
        from core.utils import sumar_dias_habiles
        if not self.radicado:
            anio = timezone.localtime(self.fecha_radicacion).year
            self.radicado = Consecutivo.siguiente(f"PQR{anio}", f"PQR-{anio}", 5)
        if not self.fecha_vencimiento:
            self.fecha_vencimiento = sumar_dias_habiles(timezone.localtime(self.fecha_radicacion).date(),
                                                        Empresa.get().dias_habiles_pqr)
        if self.suscriptor and not self.nombre_solicitante:
            self.nombre_solicitante = self.suscriptor.nombre
        super().save(*args, **kwargs)

    @property
    def abierta(self):
        return self.estado in ("RADICADA", "EN_TRAMITE")

    @property
    def dias_restantes(self):
        return (self.fecha_vencimiento - timezone.localdate()).days if self.abierta else None

    @property
    def vencida(self):
        return self.abierta and self.fecha_vencimiento < timezone.localdate()
