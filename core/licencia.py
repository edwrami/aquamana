"""Licencia de uso de SIAA (ERAsoft · Edwin Ramírez).

La licencia la emite ERAsoft con su app de licencias y va firmada digitalmente (Ed25519): SIAA solo tiene la clave
pública, así que nadie puede crear ni modificar una licencia válida. SIAA la consulta en la nube (tabla
licencia_siaa) cada 30 minutos y guarda la última válida para funcionar sin internet. Se rechazan licencias más
antiguas que la última vista (no se puede «volver» a una licencia anterior) y se toma la fecha más alta vista para que
atrasar el reloj del computador no sirva.
"""
import base64
import datetime
import json
import logging
import os
from pathlib import Path

from django.conf import settings
from django.shortcuts import redirect, render
from django.utils import timezone

log = logging.getLogger("siaa.licencia")
CLAVE_PUBLICA = "orO/ork4SBMc9cw4gABuApeKbad1XZQCM/sEFg4EcHU="
DIAS_AVISO = 30
CONTACTO = "ERAsoft · Edwin Ramírez"


def cliente():
    return os.environ.get("SIAA_CLIENTE", "aquamana")


def _archivo():
    return Path(getattr(settings, "BD_LOCAL", settings.BASE_DIR / "datos" / "x")).parent / "licencia.json"


def verificar(texto):
    """Devuelve el contenido de una licencia firmada (dict) o None si la firma no es válida."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        sobre = json.loads(texto) if isinstance(texto, str) else texto
        datos = base64.b64decode(sobre["datos"])
        Ed25519PublicKey.from_public_bytes(base64.b64decode(CLAVE_PUBLICA)).verify(
            base64.b64decode(sobre["firma"]), datos)
        lic = json.loads(datos)
        return lic if lic.get("cliente") == cliente() else None
    except (InvalidSignature, KeyError, ValueError, TypeError):
        return None


def _cache():
    try:
        return json.loads(_archivo().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _guardar_cache(c):
    try:
        _archivo().parent.mkdir(parents=True, exist_ok=True)
        _archivo().write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def aceptar(sobre_texto, origen="nube"):
    """Guarda una licencia si es válida y no es más antigua que la última conocida."""
    lic = verificar(sobre_texto)
    if not lic:
        return False, "La licencia no es válida (firma incorrecta o es de otro cliente)."
    c = _cache()
    actual = verificar(c["sobre"]) if c.get("sobre") else None
    if actual and lic.get("emitida", "") < actual.get("emitida", ""):
        return False, "Esa licencia es más antigua que la vigente."
    c["sobre"] = sobre_texto if isinstance(sobre_texto, str) else json.dumps(sobre_texto)
    c["origen"] = origen
    _guardar_cache(c)
    return True, "Licencia aplicada."


URL_LICENCIAS = "https://raw.githubusercontent.com/edwrami/erasoft-licencias/main/licencias/{cliente}.lic"


def actualizar_desde_nube():
    """Consulta la licencia publicada por ERAsoft (llamado por el ciclo de sincronización y al iniciar).
    Fuente principal: el repositorio de licencias de ERAsoft (solo ERAsoft puede escribir allí)."""
    import requests
    try:
        r = requests.get(os.environ.get("SIAA_LICENCIA_URL", URL_LICENCIAS).format(cliente=cliente()),
                         params={"t": int(timezone.now().timestamp())}, timeout=8)
        if r.ok and r.text.strip().startswith("{"):
            ok, _ = aceptar(r.text.strip(), "erasoft")
            c = _cache()
            c["ultima_consulta"] = timezone.now().isoformat()
            _guardar_cache(c)
            return ok
    except Exception as e:  # noqa: BLE001
        log.info("No se pudo consultar la licencia en ERAsoft: %s", e)
    url = os.environ.get("NEXT_PUBLIC_SUPABASE_URL") or getattr(settings, "SUPABASE_URL", "")
    clave = os.environ.get("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "")
    if not url or not clave:
        return False
    try:
        r = requests.get(f"{url.rstrip('/')}/rest/v1/licencia_siaa", params={"cliente": f"eq.{cliente()}",
                         "select": "sobre"}, headers={"apikey": clave}, timeout=8)
        if r.ok and r.json():
            ok, _ = aceptar(r.json()[0]["sobre"])
            c = _cache()
            c["ultima_consulta"] = timezone.now().isoformat()
            _guardar_cache(c)
            return ok
    except Exception as e:  # noqa: BLE001  (sin internet: se usa la licencia guardada)
        log.info("No se pudo consultar la licencia: %s", e)
    return False


def hoy_confiable():
    """Fecha de hoy, sin permitir que se atrase el reloj del computador para evitar el vencimiento."""
    c = _cache()
    hoy = timezone.localdate()
    vista = c.get("fecha_maxima")
    if vista and vista > hoy.isoformat():
        return datetime.date.fromisoformat(vista)
    if vista != hoy.isoformat():
        c["fecha_maxima"] = hoy.isoformat()
        _guardar_cache(c)
    return hoy


def estado():
    """{"estado": ACTIVA | POR_VENCER | VENCIDA | BLOQUEADA | SIN_LICENCIA, "dias": n, "lic": {...}}"""
    c = _cache()
    lic = verificar(c["sobre"]) if c.get("sobre") else None
    if not lic:
        return {"estado": "SIN_LICENCIA", "dias": 0, "lic": {}}
    if lic.get("estado") == "BLOQUEADA":
        return {"estado": "BLOQUEADA", "dias": 0, "lic": lic}
    vence = datetime.date.fromisoformat(lic["vence"])
    dias = (vence - hoy_confiable()).days
    if dias < 0:
        return {"estado": "VENCIDA", "dias": dias, "lic": lic}
    return {"estado": "POR_VENCER" if dias <= DIAS_AVISO else "ACTIVA", "dias": dias, "lic": lic}


def _exento(request):
    return request.path.startswith(("/licencia", "/static", "/ingresar", "/salir", "/respaldo/automatico"))


class LicenciaMiddleware:
    """Si la licencia está vencida, bloqueada o no existe, SIAA solo muestra la página de licencia."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not getattr(settings, "TESTING", False) and not _exento(request):
            e = estado()
            request.licencia = e
            if e["estado"] in ("VENCIDA", "BLOQUEADA", "SIN_LICENCIA"):
                return redirect("licencia")
        return self.get_response(request)


def pagina(request):
    if request.method == "POST":
        if request.FILES.get("archivo"):
            ok, msg = aceptar(request.FILES["archivo"].read().decode("utf-8", errors="replace"), "archivo")
        else:
            ok, msg = actualizar_desde_nube(), "Se consultó la licencia en la nube."
            msg = "Licencia actualizada desde la nube." if ok else "No se encontró una licencia nueva en la nube."
        from django.contrib import messages
        (messages.success if ok else messages.error)(request, msg)
        return redirect("licencia")
    return render(request, "core/licencia.html", {"e": estado(), "contacto": CONTACTO, "cliente": cliente()})


def contexto(request):
    if getattr(settings, "TESTING", False) or not getattr(request, "user", None) or not request.user.is_authenticated:
        return {}
    e = getattr(request, "licencia", None) or estado()
    return {"licencia": e} if e["estado"] == "POR_VENCER" else {}
