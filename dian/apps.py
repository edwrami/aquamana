from django.apps import AppConfig


class DianConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "dian"
    verbose_name = "Facturación electrónica y DIAN"

    def ready(self):
        from sincronizacion import motor

        from . import senales  # noqa: F401
        from .servicios import enviar_pendientes
        if enviar_pendientes not in motor.ENTRADAS:
            motor.ENTRADAS.append(enviar_pendientes)
