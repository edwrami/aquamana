"""Arranque en Railway: nunca deja el servicio caído.

Prepara la base de datos y los archivos; si algo falla (falta una variable, Supabase no responde, contraseña
equivocada...) guarda el motivo y arranca igual, y SIAA muestra una página en español explicando qué corregir.
"""
import os
import subprocess
import sys
from pathlib import Path

ERROR = Path(os.environ.get("SIAA_ERROR_ARRANQUE", "/tmp/siaa_error_arranque.txt"))


def correr(*args):
    r = subprocess.run([sys.executable, "manage.py", *args], capture_output=True, text=True)
    print(r.stdout[-4000:], r.stderr[-4000:], flush=True)
    return r


def main():
    ERROR.unlink(missing_ok=True)
    r = correr("migrate", "--noinput")
    if r.returncode != 0:
        lineas = [l for l in (r.stderr or r.stdout).strip().splitlines() if l.strip()]
        ERROR.write_text(lineas[-1] if lineas else "Error desconocido al preparar la base de datos.", encoding="utf-8")
    correr("collectstatic", "--noinput")
    puerto = os.environ.get("PORT", "8000")
    os.execvp("gunicorn", ["gunicorn", "config.wsgi", "--bind", f"0.0.0.0:{puerto}", "--workers", "2",
                           "--threads", "4", "--timeout", "120"])


if __name__ == "__main__":
    main()
