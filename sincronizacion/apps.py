from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _instalar(sender, using="default", **kwargs):
    from django.conf import settings

    from .motor import instalar_disparadores

    if using == "default" and settings.SIAA_MODO == "servidor":
        instalar_disparadores()


class SincronizacionConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "sincronizacion"
    verbose_name = "Sincronización con la nube"

    def ready(self):
        post_migrate.connect(_instalar, sender=self)
