from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _proteger(sender, using="default", **kwargs):
    """Supabase da permisos a anon sobre tablas nuevas: después de cada migración se vuelven a cerrar."""
    from django.db import connections

    from . import sql
    if connections[using].vendor == "postgresql" and "supabase" in str(connections[using].settings_dict.get("HOST")):
        with connections[using].cursor() as c:
            c.execute(sql.PROTEGER)


class MovilConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "movil"
    verbose_name = "App móvil de lecturas"

    def ready(self):
        post_migrate.connect(_proteger, sender=self)
        from sincronizacion import motor

        from .servicios import publicar_padron, recibir_lecturas
        for f in (publicar_padron, recibir_lecturas):
            if f not in motor.ENTRADAS:
                motor.ENTRADAS.append(f)
