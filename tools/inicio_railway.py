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


def solo_recoleccion():
    return os.environ.get("SIAA_SOLO_RECOLECCION") == "1" or Path("SOLO_RECOLECCION").exists()


def main():
    ERROR.unlink(missing_ok=True)
    # La app de recolección usa la base de SIAA pero no la modifica: las tablas las crea SIAA (servidor u oficina).
    r = subprocess.CompletedProcess([], 0) if solo_recoleccion() else correr("migrate", "--noinput")
    if r.returncode != 0:
        lineas = [l for l in (r.stderr or r.stdout).strip().splitlines() if l.strip()]
        ERROR.write_text(lineas[-1] if lineas else "Error desconocido al preparar la base de datos.", encoding="utf-8")
    correr("collectstatic", "--noinput")
    if not solo_recoleccion():
        # la licencia se guarda en un archivo del contenedor, que Railway borra en cada despliegue: se recupera
        # de la nube al arrancar (si no, la versión web quedaría en «Este SIAA aún no tiene licencia»)
        correr("shell", "-c", "from core.licencia import actualizar_desde_nube; actualizar_desde_nube()")
    puerto = os.environ.get("PORT", "8000")
    os.execvp("gunicorn", ["gunicorn", "config.wsgi", "--bind", f"0.0.0.0:{puerto}", "--workers", "2",
                           "--threads", "4", "--timeout", "120"])


if __name__ == "__main__":
    main()
