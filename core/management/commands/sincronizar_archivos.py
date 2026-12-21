"""Sincroniza la carpeta local del Escritorio (SIAA_Archivos/archivos) con Supabase Storage.

    python manage.py sincronizar_archivos            # sube lo que falte en Supabase y baja lo que falte aquí
    python manage.py sincronizar_archivos --solo-subir
"""
import os

import requests
from django.conf import settings
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand

from core.storage import SupabaseStorage

REGISTRO = ".subidos.txt"  # archivos ya confirmados en Supabase desde este computador


def listar_remoto(remoto, prefijo=""):
    """Lista recursivamente los archivos del bucket."""
    archivos, offset = [], 0
    while True:
        r = requests.post(
            f"{remoto.base}/storage/v1/object/list/{remoto.bucket}",
            json={"prefix": prefijo, "limit": 1000, "offset": offset},
            headers=remoto._headers(),
            timeout=60,
        )
        r.raise_for_status()
        items = r.json()
        for it in items:
            ruta = f"{prefijo}{it['name']}"
            if it.get("id") is None:  # carpeta
                archivos += listar_remoto(remoto, ruta + "/")
            elif it["name"] != ".emptyFolderPlaceholder":
                archivos.append(ruta)
        if len(items) < 1000:
            return archivos
        offset += 1000


class Command(BaseCommand):
    help = "Sube a Supabase los archivos locales pendientes y descarga los que falten en este computador."

    def add_arguments(self, parser):
        parser.add_argument("--solo-subir", action="store_true")

    def handle(self, *args, **opts):
        raiz = settings.MEDIA_ROOT
        os.makedirs(raiz, exist_ok=True)
        remoto = SupabaseStorage()
        if not remoto.configurado:
            self.stdout.write("Supabase Storage no está configurado en .env: solo copia local.")
            return

        reg_path = os.path.join(settings.CARPETA_LOCAL, REGISTRO)
        subidos = set()
        if os.path.exists(reg_path):
            with open(reg_path, encoding="utf-8") as f:
                subidos = {l.strip() for l in f if l.strip()}

        try:
            en_remoto = set(listar_remoto(remoto))
        except Exception as e:
            self.stdout.write(self.style.WARNING(f"Sin conexión con Supabase Storage ({e}). Se reintentará luego."))
            return
        subidos |= en_remoto

        locales = []
        for carpeta, _, nombres in os.walk(raiz):
            for n in nombres:
                locales.append(os.path.relpath(os.path.join(carpeta, n), raiz).replace("\\", "/"))

        ok = fallos = 0
        for nombre in locales:
            if nombre in subidos:
                continue
            if default_storage.subir_remoto(nombre):
                subidos.add(nombre)
                ok += 1
            else:
                fallos += 1

        bajados = 0
        if not opts["solo_subir"]:
            for nombre in en_remoto - set(locales):
                if default_storage.traer_de_remoto(nombre):
                    bajados += 1

        with open(reg_path, "w", encoding="utf-8") as f:
            f.write("\n".join(sorted(subidos)))
        msg = f"Archivos: {ok} subidos a Supabase, {bajados} descargados a {raiz}"
        if fallos:
            msg += f", {fallos} pendientes (revise la clave SUPABASE_SERVICE_KEY o las políticas del bucket)"
        self.stdout.write(self.style.SUCCESS(msg) if not fallos else self.style.WARNING(msg))
