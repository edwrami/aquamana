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
            from sincronizacion import motor
            nube_con_datos = False
            if motor.hay_nube() and motor.nube_disponible():
                try:
                    nube_con_datos = Suscriptor.objects.using("nube").exists()
                except Exception:
                    nube_con_datos = False
            if nube_con_datos:
                self.stdout.write("Base local vacía: descargando la información de Supabase...")
                call_command("sincronizar", descargar_todo=True)
            elif os.environ.get("SIAA_DEMO") == "1":
                self.stdout.write("Base de datos vacía: cargando parámetros y datos de demostración...")
                call_command("cargar_demo")
            else:
                self.stdout.write("Base de datos nueva: cargando la parametrización inicial...")
                call_command("cargar_demo", sin_demo=True)

        self.completar_rol_administrador()
        self.completar_rol_talento()
        self.completar_rol_recoleccion()
        from core.licencia import actualizar_desde_nube
        actualizar_desde_nube()
        call_command("sincronizar_archivos")
        self.respaldo()

    def completar_rol_administrador(self):
        """El rol «Gerente / Administrador» recibe los permisos de todos los módulos, también los que se agregan
        en actualizaciones (así el administrador nunca queda sin ver una pantalla nueva)."""
        from django.contrib.auth.models import Group, Permission

        from core.alcance import ROL_ADMINISTRADOR
        from core.management.commands.cargar_demo import APPS

        grupo = Group.objects.filter(name=ROL_ADMINISTRADOR).first()
        if grupo:
            grupo.permissions.add(*Permission.objects.filter(content_type__app_label__in=APPS + ["auth", "sincronizacion"]))

    def completar_rol_talento(self):
        """Instalaciones anteriores al módulo de talento humano: el rol de nómina recibe sus permisos una sola vez
        (mientras el rol conserve al menos un permiso de talento humano, no se modifica)."""
        from django.contrib.auth.models import Group, Permission

        grupo = Group.objects.filter(name="Talento humano y nómina").first()
        if grupo and not grupo.permissions.filter(content_type__app_label="talento").exists():
            grupo.permissions.add(*Permission.objects.filter(content_type__app_label="talento"))

    def completar_rol_recoleccion(self):
        """Instalaciones anteriores al módulo de recolección: crea su rol una sola vez."""
        from django.contrib.auth.models import Group, Permission

        grupo, creado = Group.objects.get_or_create(name="Recolección (camiones y ciudadanos)")
        if creado:
            grupo.permissions.add(*Permission.objects.filter(content_type__app_label="recoleccion"))

    def respaldo(self):
        hoy = datetime.date.today().strftime("%Y-%m-%d")
        self.copia_base(hoy)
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

    def copia_base(self, hoy):
        """Copia exacta de la base local SQLite (sirve para restaurar el servidor completo)."""
        import sqlite3

        if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3":
            return
        destino = settings.RESPALDOS_DIR / f"siaa_{hoy}.sqlite3"
        if destino.exists():
            return
        origen = sqlite3.connect(str(settings.DATABASES["default"]["NAME"]))
        copia = sqlite3.connect(str(destino))
        with copia:
            origen.backup(copia)
        origen.close()
        copia.close()
        for a in sorted(settings.RESPALDOS_DIR.glob("siaa_*.sqlite3"))[:-CONSERVAR]:
            a.unlink()
