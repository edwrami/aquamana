"""Configuración de SIAA - Sistema Integral de Acueducto y Alcantarillado."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except ImportError:
    pass

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-inseguro-cambie-esta-clave-en-produccion")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",")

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
    "reportes",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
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
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Base de datos: Supabase (PostgreSQL) si DATABASE_URL está definida en .env; si no, SQLite local.
DATABASE_URL = os.environ.get("DATABASE_URL", "")
if DATABASE_URL:
    import dj_database_url

    DATABASES = {"default": dj_database_url.parse(DATABASE_URL, conn_max_age=60, conn_health_checks=True)}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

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
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "inicio"
LOGOUT_REDIRECT_URL = "login"

# Token para la API de lecturas en campo (app móvil). Vacío = sin token (solo desarrollo).
API_TOKEN = os.environ.get("SIAA_API_TOKEN", "")
