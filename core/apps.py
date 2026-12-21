from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "Configuración general"

    def ready(self):
        from . import auditoria  # noqa: F401  (registra las señales de auditoría)
