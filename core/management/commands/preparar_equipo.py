"""Prepara este computador al iniciar SIAA (lo ejecuta iniciar.bat):

1. Crea la carpeta Escritorio/SIAA_Archivos (archivos y respaldos).
2. Si la base de datos está vacía, carga parámetros y datos de demostración (una sola vez para todos).
3. Sincroniza los archivos con Supabase Storage.
4. Guarda un respaldo diario de la base de datos en SIAA_Archivos/respaldos (se conservan los últimos 15).
"""
import datetime
import os

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

CONSERVAR = 15


class Command(BaseCommand):
    help = "Prepara la carpeta local, la base de datos, la sincronización y el respaldo diario."

    def handle(self, *args, **opts):
        os.makedirs(settings.MEDIA_ROOT, exist_ok=True)
        os.makedirs(settings.RESPALDOS_DIR, exist_ok=True)
        self.stdout.write(f"Carpeta local: {settings.CARPETA_LOCAL}")

        from suscriptores.models import Suscriptor

        if not Suscriptor.objects.exists():
            self.stdout.write("Base de datos vacía: cargando parámetros y datos de demostración...")
            call_command("cargar_demo")

        call_command("sincronizar_archivos")
        self.respaldo()

    def respaldo(self):
        hoy = datetime.date.today().strftime("%Y-%m-%d")
        destino = settings.RESPALDOS_DIR / f"siaa_{hoy}.json"
        if destino.exists():
            return
        try:
            with open(destino, "w", encoding="utf-8") as f:
                call_command("dumpdata", exclude=["contenttypes", "auth.permission", "sessions", "admin.logentry"],
                             natural_foreign=True, indent=1, stdout=f)
        except Exception as e:
            destino.unlink(missing_ok=True)
            self.stdout.write(self.style.WARNING(f"No se pudo crear el respaldo: {e}"))
            return
        antiguos = sorted(settings.RESPALDOS_DIR.glob("siaa_*.json"))[:-CONSERVAR]
        for a in antiguos:
            a.unlink()
        self.stdout.write(self.style.SUCCESS(f"Respaldo guardado: {destino}"))
