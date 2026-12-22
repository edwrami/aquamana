"""Lectura y escritura segura de variables del archivo .env del servidor (solo administradores)."""
import os
from pathlib import Path

from django.conf import settings

ENV = Path(getattr(settings, "ENV_FILE", Path(settings.BASE_DIR) / ".env"))


def poner(valores):
    lineas = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    pendientes = dict(valores)
    for i, l in enumerate(lineas):
        clave = l.split("=", 1)[0].strip().lstrip("# ").strip()
        if clave in pendientes and ("=" in l):
            lineas[i] = f"{clave}={pendientes.pop(clave)}"
    for clave, valor in pendientes.items():
        lineas.append(f"{clave}={valor}")
    ENV.parent.mkdir(parents=True, exist_ok=True)
    ENV.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    for clave, valor in valores.items():
        os.environ[clave] = valor
