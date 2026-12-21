"""Almacenamiento de archivos (MEDIA).

EspejoStorage guarda cada archivo en la carpeta local del Escritorio (SIAA_Archivos) y además lo
sube a Supabase Storage (bucket "aquamana"). Si no hay internet o Supabase rechaza la subida, el
archivo queda en la carpeta local y se sube después con `python manage.py sincronizar_archivos`
(iniciar.bat lo ejecuta en cada arranque). Si un archivo no está en este computador, se descarga
de Supabase la primera vez que se abre y queda copiado en la carpeta local.
"""
import logging
import mimetypes
from urllib.parse import quote

import requests
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, Storage
from django.urls import reverse
from django.utils.deconstruct import deconstructible

log = logging.getLogger("siaa.storage")


def _norm(name):
    return str(name).replace("\\", "/")


@deconstructible
class SupabaseStorage(Storage):
    """Acceso directo a Supabase Storage mediante su API REST."""

    def __init__(self, bucket=None):
        self.base = settings.SUPABASE_URL.rstrip("/")
        self.key = settings.SUPABASE_KEY
        self.bucket = bucket or settings.SUPABASE_BUCKET

    @property
    def configurado(self):
        return bool(self.base and self.key and self.bucket)

    def _headers(self, extra=None):
        h = {"apikey": self.key, "Authorization": f"Bearer {self.key}"}
        if extra:
            h.update(extra)
        return h

    def _obj(self, name, kind="object"):
        return f"{self.base}/storage/v1/{kind}/{self.bucket}/{quote(_norm(name))}"

    def subir(self, name, data, content_type=None, reemplazar=False):
        ctype = content_type or mimetypes.guess_type(name)[0] or "application/octet-stream"
        r = requests.post(
            self._obj(name),
            data=data,
            headers=self._headers({"Content-Type": ctype, "x-upsert": "true" if reemplazar else "false"}),
            timeout=60,
        )
        if r.status_code >= 400 and "Duplicate" not in r.text and "already exists" not in r.text:
            raise IOError(f"Supabase Storage: error al subir '{name}': {r.status_code} {r.text}")

    def _save(self, name, content):
        name = _norm(name)
        if hasattr(content, "seek"):
            content.seek(0)
        self.subir(name, content.read(), getattr(content, "content_type", None))
        return name

    def descargar(self, name):
        r = requests.get(self._obj(name, "object/authenticated"), headers=self._headers(), timeout=60)
        if r.status_code >= 400:
            raise FileNotFoundError(name)
        return r.content

    def _open(self, name, mode="rb"):
        return ContentFile(self.descargar(name), name=name)

    def exists(self, name):
        r = requests.head(self._obj(name, "object/authenticated"), headers=self._headers(), timeout=30)
        return r.status_code == 200

    def delete(self, name):
        requests.delete(
            f"{self.base}/storage/v1/object/{self.bucket}",
            json={"prefixes": [_norm(name)]},
            headers=self._headers(),
            timeout=30,
        )

    def size(self, name):
        r = requests.head(self._obj(name, "object/authenticated"), headers=self._headers(), timeout=30)
        return int(r.headers.get("Content-Length", 0))

    def url(self, name):
        return self._obj(name, "object/public")


@deconstructible
class EspejoStorage(FileSystemStorage):
    """Copia local en el Escritorio + copia en Supabase Storage."""

    def __init__(self, **kwargs):
        kwargs.setdefault("location", settings.MEDIA_ROOT)
        super().__init__(**kwargs)

    @property
    def remoto(self):
        return SupabaseStorage()

    def _save(self, name, content):
        name = super()._save(name, content)
        self.subir_remoto(name)
        return name

    def subir_remoto(self, name):
        """Sube un archivo local a Supabase. Devuelve True si quedó arriba."""
        remoto = self.remoto
        if not remoto.configurado:
            return False
        try:
            with open(self.path(name), "rb") as f:
                remoto.subir(_norm(name), f.read())
            return True
        except Exception as e:  # sin internet, sin permisos, etc.: queda pendiente
            log.warning("No se pudo subir %s a Supabase (queda en copia local): %s", name, e)
            return False

    def traer_de_remoto(self, name):
        """Si el archivo no está en este computador, lo descarga de Supabase a la carpeta local."""
        if super().exists(name) or not self.remoto.configurado:
            return super().exists(name)
        try:
            data = self.remoto.descargar(name)
        except Exception:
            return False
        ruta = self.path(name)
        import os

        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "wb") as f:
            f.write(data)
        return True

    def exists(self, name):
        if super().exists(name):
            return True
        try:
            return self.remoto.configurado and self.remoto.exists(name)
        except Exception:
            return False

    def delete(self, name):
        super().delete(name)
        try:
            if self.remoto.configurado:
                self.remoto.delete(name)
        except Exception as e:
            log.warning("No se pudo borrar %s en Supabase: %s", name, e)

    def url(self, name):
        return reverse("archivo", args=[_norm(name)])
