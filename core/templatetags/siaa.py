import datetime
from decimal import Decimal

from django import template
from django.db import models
from django.utils import timezone
from django.utils.html import format_html

from core import utils

register = template.Library()

COLORES = {
    "ACTIVO": "success", "PAGADA": "success", "APLICADO": "success", "EJECUTADA": "success",
    "RESPONDIDA": "success", "CERRADA": "secondary", "CUMPLIDO": "success", "INSTALADO": "success",
    "FACTURADO": "primary", "ABIERTO": "info", "VIGENTE": "primary",
    "PENDIENTE": "warning", "PARCIAL": "info", "RADICADA": "warning", "ASIGNADA": "info",
    "EN_EJECUCION": "primary", "EN_TRAMITE": "info", "BODEGA": "secondary",
    "SUSPENDIDO": "warning", "CORTADO": "danger", "RETIRADO": "dark", "ANULADA": "dark", "ANULADO": "dark",
    "CANCELADA": "dark", "DANADO": "danger", "FINANCIADA": "secondary", "VENCIDA": "danger",
    "ALTA": "danger", "URGENTE": "danger", "MEDIA": "warning", "BAJA": "secondary",
}


@register.filter
def moneda(valor):
    return utils.moneda(valor)


@register.filter
def numero(valor, decimales=0):
    return utils.numero(valor, decimales)


@register.filter
def estado(valor, etiqueta=None):
    color = COLORES.get(str(valor), "secondary")
    return format_html('<span class="badge text-bg-{}">{}</span>', color, etiqueta or valor)


@register.simple_tag
def badge(obj, campo):
    valor = getattr(obj, campo)
    etiqueta = getattr(obj, f"get_{campo}_display")()
    return estado(valor, etiqueta)


@register.simple_tag
def celda(obj, ruta):
    valor = obj
    campo_final = None
    for parte in ruta.split("."):
        if valor is None:
            break
        campo_final = parte
        mostrar = getattr(valor, f"get_{parte}_display", None)
        if parte == "estado" and callable(mostrar):
            return estado(getattr(valor, parte), mostrar())
        valor = mostrar() if callable(mostrar) else getattr(valor, parte, None)
        if callable(valor) and not isinstance(valor, models.Model):
            valor = valor()
    if valor is None or valor == "":
        return "—"
    if isinstance(valor, bool):
        return format_html('<i class="bi bi-{} text-{}"></i>', "check-circle-fill" if valor else "x-circle",
                           "success" if valor else "muted")
    if isinstance(valor, datetime.datetime):
        return timezone.localtime(valor).strftime("%d/%m/%Y %H:%M")
    if isinstance(valor, datetime.date):
        return valor.strftime("%d/%m/%Y")
    if isinstance(valor, Decimal):
        if campo_final and any(p in campo_final for p in ("valor", "saldo", "total", "deuda", "cargo",
                                                         "cf_", "m3_", "debito", "credito", "costo",
                                                         "capital", "interes", "cuota")):
            return utils.moneda(valor)
        return utils.numero(valor, 2)
    if isinstance(valor, models.fields.files.FieldFile):
        return format_html('<a href="{}" target="_blank">Ver archivo</a>', valor.url) if valor else "—"
    return valor


@register.simple_tag(takes_context=True)
def url_con(context, **kwargs):
    """Reemplaza parámetros GET conservando los demás."""
    params = context["request"].GET.copy()
    for k, v in kwargs.items():
        params[k] = v
    return "?" + params.urlencode()
