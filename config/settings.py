"""Configuración de SIAA - Sistema Integral de Acueducto y Alcantarillado."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

try:
    from dotenv import load_dotenv

    # Instalado con SIAA_Instalador.exe: la configuración vive fuera de la carpeta del programa (C:\SIAA\config)
    ENV_FILE = Path(os.environ.get("SIAA_ENV_FILE") or (BASE_DIR / ".env"))
    load_dotenv(ENV_FILE)
except ImportError:
    ENV_FILE = BASE_DIR / ".env"

import sys

TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"
EN_RAILWAY = bool(os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("RAILWAY_PROJECT_ID"))
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-inseguro-cambie-esta-clave-en-produccion")
DEBUG = os.environ.get("DJANGO_DEBUG", "0" if EN_RAILWAY else "1") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",")
CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o]
if os.environ.get("RAILWAY_PUBLIC_DOMAIN"):
    CSRF_TRUSTED_ORIGINS.append(f"https://{os.environ['RAILWAY_PUBLIC_DOMAIN']}")
if EN_RAILWAY:  # detrás del proxy HTTPS de Railway
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # Módulos del sistema
    "core",
    "suscriptores",
    "tarifas",
    "lecturas",
    "facturacion",
    "recaudo",
    "cartera",
    "pqr",
    "operaciones",
    "contabilidad",
    "almacen",
    "tesoreria",
    "presupuesto",
    "aseo",
    "documental",
    "nomina",
    "talento",
    "recoleccion",
    "coactivo",
    "tributos",
    "planeacion",
    "asistente",
    "dian",
    "contratacion",
    "migracion",
    "reportes",
    "sincronizacion",
    "movil",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "core.inicial.ProblemaRailwayMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "recoleccion.middleware.SoloRecoleccionMiddleware",
    "core.auditoria.AuditoriaMiddleware",
    "core.inicial.ConfiguracionInicialMiddleware",
    "core.inicial.SinNubeMiddleware",
    "core.licencia.LicenciaMiddleware",
    "core.inicial.WebSegunAdministradorMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.empresa",
                "sincronizacion.context_processors.estado",
                "core.licencia.contexto",
                "recoleccion.context_processors.app",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ------------------------------------------------------------------------------------------- bases de datos
# SIAA_MODO:
#   servidor -> la base principal es local (este PC es el servidor de la oficina); funciona sin internet.
#               Un proceso aparte (python manage.py sincronizar --continuo) copia todo a Supabase cuando hay
#               conexión y trae las lecturas tomadas con la app Android.
#   nube     -> trabaja directo sobre Supabase (necesita internet todo el tiempo).
#   local    -> solo base local, sin Supabase (pruebas o instalaciones aisladas).
DATABASE_URL = os.environ.get("DATABASE_URL", "")
SIAA_MODO = os.environ.get("SIAA_MODO", "nube" if EN_RAILWAY else ("servidor" if DATABASE_URL else "local"))
# En Railway nunca se detiene el servicio: si falta configurar algo, SIAA arranca y solo muestra qué corregir
# (core.inicial.ProblemaRailwayMiddleware). Los datos nunca se guardan en el contenedor.
RAILWAY_PROBLEMA = ""
if EN_RAILWAY:
    _err = Path(os.environ.get("SIAA_ERROR_ARRANQUE", "/tmp/siaa_error_arranque.txt"))
    if not DATABASE_URL:
        RAILWAY_PROBLEMA = "Falta la variable DATABASE_URL (la conexión de Supabase)."
    elif SIAA_MODO != "nube":
        RAILWAY_PROBLEMA = f"La variable SIAA_MODO vale «{SIAA_MODO}»; en Railway debe ser «nube»."
    elif "supabase" not in DATABASE_URL.split("@")[-1].lower() and not os.environ.get("SIAA_PERMITIR_OTRA_BD"):
        RAILWAY_PROBLEMA = ("La variable DATABASE_URL apunta a una base de datos que no es Supabase (" +
                            DATABASE_URL.split("@")[-1].split("/")[0].split(":")[0] + "). Así la versión web "
                            "trabajaría con datos distintos a los de la oficina. Cámbiela por la dirección Session "
                            "pooler de Supabase y elimine la base Postgres de Railway si la creó.")
    elif _err.exists():
        RAILWAY_PROBLEMA = "No se pudo conectar con Supabase: " + _err.read_text(encoding="utf-8")[:500]
    if RAILWAY_PROBLEMA:
        DATABASE_URL, SIAA_MODO = "", "local"
        os.environ.setdefault("SIAA_BD_LOCAL", "/tmp/siaa_sin_configurar.sqlite3")
if SIAA_MODO == "ambos":  # servidor local + nube, sincronizados en los dos sentidos
    SIAA_MODO = "servidor"
BD_LOCAL = Path(os.environ.get("SIAA_BD_LOCAL") or (BASE_DIR / "datos" / "siaa.sqlite3"))
if SIAA_MODO == "local" and not os.environ.get("SIAA_BD_LOCAL") and (BASE_DIR / "db.sqlite3").exists():
    BD_LOCAL = BASE_DIR / "db.sqlite3"  # compatibilidad con instalaciones anteriores
BD_LOCAL.parent.mkdir(parents=True, exist_ok=True)
if (BD_LOCAL.parent / "restaurar.sqlite3").exists():  # restauración total preparada desde Respaldos completos
    import datetime as _dt
    import shutil as _sh
    if BD_LOCAL.exists():
        _sh.move(str(BD_LOCAL), str(BD_LOCAL.with_name(f"antes_de_restaurar_{_dt.datetime.now():%Y%m%d_%H%M%S}.sqlite3")))
    for _extra in ("-wal", "-shm"):
        _p = Path(str(BD_LOCAL) + _extra)
        if _p.exists():
            _p.unlink()
    _sh.move(str(BD_LOCAL.parent / "restaurar.sqlite3"), str(BD_LOCAL))

_sqlite = {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": BD_LOCAL,
    # WAL permite que varios usuarios de la red lean mientras otro escribe; IMMEDIATE evita bloqueos.
    "OPTIONS": {"timeout": 30, "transaction_mode": "IMMEDIATE",
                "init_command": "PRAGMA journal_mode=WAL;PRAGMA synchronous=NORMAL;PRAGMA foreign_keys=ON"},
}
if SIAA_MODO == "nube" and DATABASE_URL:
    import dj_database_url

    DATABASES = {"default": dj_database_url.parse(DATABASE_URL, conn_max_age=60, conn_health_checks=True)}
else:
    DATABASES = {"default": _sqlite}
    if SIAA_MODO == "servidor" and DATABASE_URL:
        import dj_database_url

        nube = dj_database_url.parse(DATABASE_URL, conn_max_age=0)
        nube.setdefault("OPTIONS", {})["connect_timeout"] = 8
        nube["TEST"] = {"MIRROR": "default"}
        DATABASES["nube"] = nube

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es-co"
TIME_ZONE = "America/Bogota"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/archivos/"


def _escritorio():
    """Carpeta Escritorio real del usuario (también si Windows la redirige a OneDrive)."""
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                ruta = Path(os.path.expandvars(winreg.QueryValueEx(k, "Desktop")[0]))
                if ruta.is_dir():
                    return ruta
        except OSError:
            pass
    for nombre in ("Desktop", "Escritorio"):
        if (Path.home() / nombre).is_dir():
            return Path.home() / nombre
    return Path.home()


# Copias locales en cada computador: Escritorio/SIAA_Archivos (archivos subidos y respaldos).
CARPETA_LOCAL = Path(os.environ.get("SIAA_CARPETA_LOCAL") or (_escritorio() / "SIAA_Archivos"))
MEDIA_ROOT = CARPETA_LOCAL / "archivos"
RESPALDOS_DIR = CARPETA_LOCAL / "respaldos"

# Supabase Storage (bucket "aquamana"): cada archivo se guarda en la carpeta local y se sube allí.
SUPABASE_URL = os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "")
SUPABASE_BUCKET = os.environ.get("SUPABASE_BUCKET", "aquamana")
STORAGES = {
    "default": {"BACKEND": "core.storage.EspejoStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "inicio"
LOGOUT_REDIRECT_URL = "login"

# Token para la API de lecturas en campo (app móvil). Vacío = sin token (solo desarrollo).
API_TOKEN = os.environ.get("SIAA_API_TOKEN", "")

# Recolección: avisos push a los celulares (python manage.py generar_claves_push) y dirección pública de SIAA
VAPID_PUBLIC_KEY = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
VAPID_PRIVATE_KEY = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
VAPID_CLAIMS_SUB = os.environ.get("VAPID_CLAIMS_SUB", "").strip()
SITE_URL = (os.environ.get("SITE_URL") or (f"https://{os.environ['RAILWAY_PUBLIC_DOMAIN']}"
                                         if os.environ.get("RAILWAY_PUBLIC_DOMAIN") else "")).rstrip("/")

# Servicio «solo recolección» (la dirección pública del antiguo Recolector): misma base de datos de SIAA, pero solo
# existen las pantallas de ciudadanos, conductores y empleados. Ninguna pantalla de SIAA queda publicada.
# El repositorio de la app de recolección (GitHub edwrami/recolector) trae el archivo SOLO_RECOLECCION: así nunca
# publica pantallas de SIAA aunque falte la variable.
SIAA_SOLO_RECOLECCION = (os.environ.get("SIAA_SOLO_RECOLECCION", "") == "1"
                         or (BASE_DIR / "SOLO_RECOLECCION").exists())
# Dirección de la app de recolección (para indicarla a quien intente entrar a SIAA con una cuenta de ciudadano)
RECOLECCION_URL = os.environ.get("RECOLECCION_URL", "").strip().rstrip("/")
if SIAA_SOLO_RECOLECCION:
    ROOT_URLCONF = "recoleccion.urls_app"
    LOGIN_URL = "/recoleccion/ingresar/"
    LOGIN_REDIRECT_URL = LOGOUT_REDIRECT_URL = "/recoleccion/"
    _SOLO_SIAA = {"core.inicial.ConfiguracionInicialMiddleware", "core.licencia.LicenciaMiddleware",
                  "core.inicial.WebSegunAdministradorMiddleware"}
    MIDDLEWARE = [m for m in MIDDLEWARE if m not in _SOLO_SIAA]
    # En la app la sesión no vence mientras se use: no se pide la clave de nuevo hasta «Cerrar sesión»
    SESSION_COOKIE_AGE = 365 * 24 * 3600
    SESSION_SAVE_EVERY_REQUEST = True

# Memoria compartida entre los procesos del servidor (Railway corre varios): avance de las migraciones y
# avisos de «camión cerca» ya enviados. En disco, para que todos los procesos vean lo mismo.
import tempfile as _tempfile  # noqa: E402
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "compartido": {"BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
                   "LOCATION": os.environ.get("SIAA_CACHE_DIR", str(Path(_tempfile.gettempdir()) / "siaa_cache")),
                   "TIMEOUT": 6 * 3600},
}
