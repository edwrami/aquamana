"""Crea en Supabase las tablas y permisos de la app Android y protege las demás tablas.

    python manage.py preparar_movil
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from movil import sql
from movil.servicios import publicar_padron


class Command(BaseCommand):
    help = "Prepara Supabase para la app Android de lecturas."

    def handle(self, *args, **o):
        alias = "nube" if "nube" in settings.DATABASES else "default"
        if connections[alias].vendor != "postgresql":
            raise CommandError("Se requiere la base de Supabase (PostgreSQL).")
        with connections[alias].cursor() as c:
            c.execute(sql.CREAR)
            c.execute(sql.PROTEGER)
            try:
                c.execute(sql.FOTOS, {"bucket": settings.SUPABASE_BUCKET})
            except Exception as e:  # noqa: BLE001
                self.stdout.write(self.style.WARNING(f"No se pudo crear la política de fotos: {e}"))
        self.stdout.write(self.style.SUCCESS("Tablas de la app creadas y demás tablas protegidas con RLS."))
        n = publicar_padron(alias, forzar=True)
        self.stdout.write(f"Padrón publicado: {n} suscriptores.")
