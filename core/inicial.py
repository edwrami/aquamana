"""Configuración inicial guiada, reinicio y actualización de SIAA desde el navegador (sin tocar archivos)."""
import io
import os
import shutil
import tempfile
import threading
import zipfile
from pathlib import Path

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import user_passes_test
from django.shortcuts import redirect, render
from django.urls import reverse

from .entorno import poner
from .forms import BaseForm
from .models import Empresa

REPO_ZIP = "https://github.com/edwrami/aquamana/archive/refs/heads/main.zip"
INSTALADO = os.environ.get("SIAA_INSTALADO") == "1"


def configurado():
    return bool(os.environ.get("SIAA_CONFIGURADO")) or getattr(settings, "TESTING", False)


class ConfiguracionInicialMiddleware:
    """Mientras SIAA no esté configurado, lleva al administrador al asistente de configuración."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        u = getattr(request, "user", None)
        if (u and u.is_authenticated and u.is_superuser and not configurado()
                and not request.path.startswith(("/configuracion-inicial", "/static", "/salir", "/archivos",
                                                 "/respaldo/automatico"))):
            return redirect("configuracion_inicial")
        return self.get_response(request)


class InicialForm(BaseForm):
    nombre = forms.CharField(label="Nombre de la empresa", max_length=200)
    nit = forms.CharField(label="NIT (con dígito de verificación, ej. 900123456-7)", max_length=30)
    municipio = forms.CharField(max_length=100)
    departamento = forms.CharField(max_length=100)
    direccion = forms.CharField(label="Dirección", max_length=200)
    telefono = forms.CharField(label="Teléfono", max_length=50, required=False)
    naturaleza = forms.ChoiceField(label="Tipo de empresa", choices=Empresa.NATURALEZAS)
    clave = forms.CharField(label="Nueva contraseña del administrador", widget=forms.PasswordInput, min_length=8,
                            help_text="Mínimo 8 caracteres. Reemplaza la contraseña inicial admin123.")
    clave2 = forms.CharField(label="Repita la contraseña", widget=forms.PasswordInput)
    modo = forms.ChoiceField(label="¿Dónde trabajará SIAA?", initial="ambos", widget=forms.RadioSelect, choices=[
        ("ambos", "Servidor local y nube, siempre idénticos (recomendado): sigue funcionando si se cae internet"),
        ("nube", "Solo en la nube (Supabase): sin internet no se puede trabajar"),
        ("local", "Solo en el servidor de la oficina: sin copia en la nube ni app de lecturas")])
    supabase_url = forms.CharField(label="Dirección del proyecto Supabase", required=False,
                                   help_text="Ej.: https://abcdefgh.supabase.co")
    supabase_clave_bd = forms.CharField(label="Contraseña de la base de datos de Supabase", required=False,
                                        widget=forms.PasswordInput(render_value=True))
    supabase_publishable = forms.CharField(label="Clave publishable (sb_publishable_...)", required=False)
    supabase_secret = forms.CharField(label="Clave secreta (sb_secret_...)", required=False,
                                      widget=forms.PasswordInput(render_value=True))
    datos_ejemplo = forms.BooleanField(label="Cargar datos de ejemplo para practicar (no en la empresa real)",
                                       required=False)

    def clean(self):
        d = super().clean()
        if d.get("clave") != d.get("clave2"):
            self.add_error("clave2", "Las contraseñas no coinciden.")
        if d.get("modo") in ("ambos", "nube") and not (d.get("supabase_url") and d.get("supabase_clave_bd")):
            self.add_error("supabase_url", "Para usar la nube escriba la dirección y la contraseña de la base de datos.")
        return d


def _cadena_bd(url, clave):
    ref = url.replace("https://", "").replace("http://", "").split(".")[0]
    from urllib.parse import quote
    return f"postgresql://postgres:{quote(clave, safe='')}@db.{ref}.supabase.co:5432/postgres?sslmode=require"


@user_passes_test(lambda u: u.is_superuser)
def configuracion_inicial(request):
    e = Empresa.get()
    inicial = {"nombre": e.nombre, "nit": e.nit, "municipio": e.municipio, "departamento": e.departamento,
               "direccion": e.direccion, "telefono": e.telefono, "naturaleza": e.naturaleza,
               "supabase_url": os.environ.get("NEXT_PUBLIC_SUPABASE_URL", ""),
               "supabase_publishable": os.environ.get("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "")}
    form = InicialForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        for campo in ("nombre", "nit", "municipio", "departamento", "direccion", "telefono", "naturaleza"):
            setattr(e, campo, d[campo])
        e.maneja_presupuesto = d["naturaleza"] in ("OFICIAL", "MIXTA")
        e.marco_contable = "CGN_EMPRESAS" if d["naturaleza"] in ("OFICIAL", "MIXTA") else "NIIF_PYMES"
        e.save()
        request.user.set_password(d["clave"])
        request.user.save()
        update_session_auth_hash(request, request.user)
        valores = {"SIAA_CONFIGURADO": "1", "DJANGO_SECRET_KEY": os.environ.get("DJANGO_SECRET_KEY") or os.urandom(32).hex(),
                   "DJANGO_DEBUG": "0", "SUPABASE_BUCKET": os.environ.get("SUPABASE_BUCKET", "aquamana")}
        if d["modo"] in ("ambos", "nube"):
            valores.update({"SIAA_MODO": d["modo"], "DATABASE_URL": _cadena_bd(d["supabase_url"], d["supabase_clave_bd"]),
                            "NEXT_PUBLIC_SUPABASE_URL": d["supabase_url"].rstrip("/"),
                            "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY": d["supabase_publishable"]})
            if d["supabase_secret"]:
                valores["SUPABASE_SERVICE_KEY"] = d["supabase_secret"]
        else:
            valores["SIAA_MODO"] = "local"
        if d["datos_ejemplo"]:
            valores["SIAA_DEMO"] = "1"
        poner(valores)
        from django.core.management import call_command
        call_command("cargar_catalogo", marco=e.marco_contable, reparametrizar=True)
        messages.success(request, "Configuración guardada. SIAA se está reiniciando para aplicarla; espere un minuto y "
                                  "vuelva a ingresar.")
        reiniciar_proceso()
        return redirect("login")
    return render(request, "core/inicial.html", {"form": form})


def reiniciar_proceso(segundos=2):
    """Cierra el servidor; SIAA.bat lo vuelve a abrir solo (con la nueva configuración)."""
    marca = Path(os.environ.get("SIAA_RAIZ", settings.BASE_DIR)) / "reiniciar.marca"
    marca.write_text("1", encoding="utf-8")
    threading.Timer(segundos, lambda: os._exit(0)).start()


@user_passes_test(lambda u: u.is_superuser)
def reiniciar(request):
    if request.method == "POST":
        messages.success(request, "SIAA se está reiniciando. Espere un minuto y vuelva a ingresar.")
        reiniciar_proceso()
        return redirect("login")
    return redirect("inicio")


def _actualizar_codigo():
    """Descarga la última versión desde GitHub y reemplaza solo el programa (no toca datos ni configuración)."""
    import requests
    destino = Path(settings.BASE_DIR)
    r = requests.get(REPO_ZIP, timeout=120)
    r.raise_for_status()
    with tempfile.TemporaryDirectory() as tmp:
        zipfile.ZipFile(io.BytesIO(r.content)).extractall(tmp)
        raiz = next(Path(tmp).iterdir())
        for item in raiz.iterdir():
            if item.name in (".env", "datos", ".git", ".venv", "staticfiles"):
                continue
            objetivo = destino / item.name
            if item.is_dir():
                shutil.copytree(item, objetivo, dirs_exist_ok=True)
            else:
                shutil.copy2(item, objetivo)


@user_passes_test(lambda u: u.is_superuser)
def actualizar(request):
    if request.method == "POST":
        if not INSTALADO:
            messages.error(request, "La actualización automática solo funciona en SIAA instalado con el instalador.")
            return redirect("inicio")
        try:
            _actualizar_codigo()
            (Path(os.environ.get("SIAA_RAIZ", settings.BASE_DIR)) / "paquetes.marca").write_text("1")
            messages.success(request, "SIAA se actualizó. Se está reiniciando; espere un minuto y vuelva a ingresar.")
            reiniciar_proceso()
            return redirect("login")
        except Exception as e:  # noqa: BLE001
            messages.error(request, f"No se pudo actualizar (¿hay internet?): {e}")
    return render(request, "core/actualizar.html", {"instalado": INSTALADO})


def url_inicial():
    return reverse("configuracion_inicial")


class SinNubeMiddleware:
    """En modo «solo nube», si se cae internet muestra un aviso claro en vez de un error."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        from django.db.utils import InterfaceError, OperationalError
        from django.http import HttpResponse
        if settings.SIAA_MODO == "nube" and isinstance(exception, (OperationalError, InterfaceError)):
            return HttpResponse(
                "<html><body style='font-family:Arial;text-align:center;margin-top:15%'><h2>Sin conexión con la nube</h2>"
                "<p>SIAA está configurado para trabajar solo en la nube y no hay internet.</p>"
                "<p>Espere a que vuelva la conexión y recargue la página. Para trabajar sin internet, el administrador "
                "puede activar el modo «Servidor local y nube».</p></body></html>", status=503)
        return None


_modo_cache = {"valor": None, "hasta": 0}


def modo_empresa():
    """Modo escogido por el administrador (guardado en la nube). En la versión web se consulta cada minuto."""
    import time

    if time.time() < _modo_cache["hasta"]:
        return _modo_cache["valor"]
    from sincronizacion.models import Estado
    try:
        valor = Estado.leer("modo_empresa", "ambos")
    except Exception:
        valor = "ambos"
    _modo_cache.update(valor=valor, hasta=time.time() + 60)
    return valor


class WebSegunAdministradorMiddleware:
    """En la versión web (Railway): si el administrador escogió «solo servidor local», la web no deja trabajar."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (getattr(settings, "EN_RAILWAY", False) and modo_empresa() == "local"
                and not request.path.startswith(("/static", "/ingresar", "/salir", "/sincronizacion", "/licencia"))):
            from django.http import HttpResponse
            enlace = ("<p><a href='/sincronizacion/'>Cambiar el modo de trabajo</a></p>"
                      if getattr(request, "user", None) and request.user.is_superuser else "")
            return HttpResponse(
                "<html><body style='font-family:Arial;text-align:center;margin-top:15%'><h2>SIAA trabaja en la oficina</h2>"
                "<p>El administrador configuró SIAA para trabajar solo en el servidor de la oficina, así que la versión "
                f"web está desactivada.</p>{enlace}<p style='color:#888'>SIAA · ERAsoft · Edwin Ramírez</p></body></html>",
                status=503)
        return self.get_response(request)


class ProblemaRailwayMiddleware:
    """En Railway, si falta configurar la conexión con Supabase, muestra qué corregir en vez de caerse."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        problema = getattr(settings, "RAILWAY_PROBLEMA", "")
        if problema and not request.path.startswith("/static"):
            from django.http import HttpResponse
            from django.utils.html import escape
            consejo = ""
            texto = problema.lower()
            if "unreachable" in texto or "resolve" in texto or "could not translate" in texto or "timeout" in texto or "timed out" in texto:
                consejo = ("Use la dirección <b>Session pooler</b> de Supabase (botón <i>Connect</i> → <i>Session "
                           "pooler</i>), no la que empieza por <code>db.</code>.")
            elif "password" in texto or "authentication" in texto:
                consejo = "La contraseña de la base de datos dentro de DATABASE_URL no es correcta."
            return HttpResponse(
                "<html><head><meta charset='utf-8'></head><body style='font-family:Arial;max-width:700px;margin:8% auto'>"
                "<h2>SIAA está en línea, pero falta terminar la configuración</h2>"
                f"<p style='background:#fff3cd;padding:12px;border-radius:6px'>{escape(problema)}</p><p>{consejo}</p>"
                "<p>Corrija las variables en Railway (servicio → <b>Variables</b>); Railway vuelve a publicar solo y "
                "esta página desaparece. Ningún dato se guardó en Railway.</p>"
                "<p style='color:#888'>SIAA · ERAsoft · Edwin Ramírez</p></body></html>", status=503)
        return self.get_response(request)
