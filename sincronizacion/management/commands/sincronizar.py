"""Sincronización con Supabase.

    python manage.py sincronizar                 # un ciclo: envía cambios locales y trae lecturas de la app
    python manage.py sincronizar --continuo      # queda corriendo (iniciar.bat lo abre en otra ventana)
    python manage.py sincronizar --descargar-todo  # instalación nueva: copia la nube a la base local
    python manage.py sincronizar --subir-todo    # vuelve a enviar todas las filas locales
"""
import os
import tempfile
import time

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from sincronizacion import motor


class Command(BaseCommand):
    help = "Sincroniza la base local del servidor con Supabase."

    def add_arguments(self, parser):
        parser.add_argument("--continuo", action="store_true")
        parser.add_argument("--intervalo", type=int, default=30, help="Segundos entre ciclos.")
        parser.add_argument("--descargar-todo", action="store_true")
        parser.add_argument("--subir-todo", action="store_true")

    def handle(self, *args, **o):
        if not motor.hay_nube():
            if o["continuo"]:  # modo solo local o solo nube: esta ventana solo hace respaldos y revisa la licencia
                from core.licencia import actualizar_desde_nube
                from core.respaldos import programados
                ultima = 0
                while True:
                    if time.time() - ultima > 1800:
                        actualizar_desde_nube()
                        ultima = time.time()
                    try:
                        programados()
                    except Exception as e:  # noqa: BLE001
                        self.stdout.write(f"Respaldo programado con error: {e}")
                    time.sleep(o["intervalo"])
            raise CommandError("No hay base en la nube configurada (SIAA_MODO=servidor y DATABASE_URL en .env).")
        if o["descargar_todo"]:
            return self.descargar()
        if o["subir_todo"]:
            n = motor.encolar_todo()
            self.stdout.write(f"{n} filas marcadas para subir.")
        import time as _t
        from pathlib import Path as _P
        marca = _P(settings.BD_LOCAL).with_name("reconciliar_nube.marca")
        if marca.exists() and motor.nube_disponible():
            try:
                motor.tomar_principal()
                n = motor.reemplazar_nube_con_local()
                self.stdout.write(f"Respaldo restaurado: la nube se iguala con la oficina ({n} registros).")
                marca.unlink()
            except Exception as e:  # noqa: BLE001
                self.stdout.write(f"No se pudo igualar la nube todavía: {e}")
        ultima_licencia = 0
        while True:
            if _t.time() - ultima_licencia > 1800:
                from core.licencia import actualizar_desde_nube
                actualizar_desde_nube()
                ultima_licencia = _t.time()
            try:
                from core.respaldos import programados
                programados()
            except Exception as e:  # noqa: BLE001
                self.stdout.write(f"Respaldo programado con error: {e}")
            r = motor.ciclo()
            if r.get("bloqueado"):
                self.stdout.write("Otro computador está registrado como servidor principal: no se envía nada "
                                  "para no duplicar información. Revise en SIAA: Sistema → Sincronización.")
            elif r.get("conexion"):
                if r["enviados"] or r["recibidos"] or r["errores"]:
                    self.stdout.write(f"{time.strftime('%H:%M:%S')} enviados {r['enviados']}, recibidos "
                                      f"{r['recibidos']}, con error {r['errores']}")
            else:
                self.stdout.write(f"{time.strftime('%H:%M:%S')} sin conexión: se trabaja local y se reintenta.")
            if not o["continuo"]:
                break
            time.sleep(o["intervalo"])

    def descargar(self):
        """Copia toda la información de la nube a la base local (solo en una base local vacía)."""
        from suscriptores.models import Suscriptor

        if Suscriptor.objects.using("default").exists():
            raise CommandError("La base local ya tiene datos. Use --subir-todo o borre datos/siaa.sqlite3.")
        if not motor.nube_disponible():
            raise CommandError("No hay conexión con Supabase.")
        self.stdout.write("Descargando la información de la nube (puede tardar varios minutos)...")
        ruta = os.path.join(tempfile.gettempdir(), "siaa_descarga.json")
        with open(ruta, "w", encoding="utf-8") as f:
            call_command("dumpdata", database="nube", natural_foreign=True, stdout=f, verbosity=0,
                         exclude=["contenttypes", "auth.permission", "sessions", "admin.logentry", "sincronizacion"])
        motor.quitar_disparadores()
        try:
            call_command("loaddata", ruta, database="default", verbosity=0)
        finally:
            motor.instalar_disparadores()
            from sincronizacion.models import Cambio
            Cambio.objects.all().delete()
            os.remove(ruta)
        # la instalación nueva reemplaza a la anterior (servidor dañado o cambiado): queda como principal
        motor.tomar_principal()
        self.stdout.write(self.style.SUCCESS("Base local lista con la información de la nube."))
