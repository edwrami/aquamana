"""Manual de usuario dentro de SIAA (docs/manual/*.md). Funciona sin internet."""
import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import render
from django.utils.html import escape
from django.utils.safestring import mark_safe

BASE = Path(settings.BASE_DIR) / "docs" / "manual"


def _html(texto):
    try:
        import markdown
        return markdown.markdown(texto, extensions=["tables"])
    except ImportError:  # conversión mínima
        lineas, out, lista = texto.splitlines(), [], None
        for l in lineas:
            m = re.match(r"^(#{1,3}) (.*)", l)
            item = re.match(r"^\s*(?:[-*]|\d+\.) (.*)", l)
            if lista and not item:
                out.append(f"</{lista}>")
                lista = None
            if m:
                n = len(m.group(1))
                out.append(f"<h{n + 2}>{escape(m.group(2))}</h{n + 2}>")
            elif item:
                tipo = "ol" if re.match(r"^\s*\d+\.", l) else "ul"
                if not lista:
                    out.append(f"<{tipo}>")
                    lista = tipo
                out.append(f"<li>{escape(item.group(1))}</li>")
            elif l.strip():
                out.append(f"<p>{escape(l)}</p>")
        if lista:
            out.append(f"</{lista}>")
        html = "\n".join(out)
        return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", re.sub(r"`(.+?)`", r"<code>\1</code>", html))


def capitulos():
    for f in sorted(BASE.glob("*.md")):
        primera = f.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
        yield f.stem, primera


@login_required
def ayuda(request, capitulo=None):
    caps = list(capitulos())
    q = request.GET.get("q", "").strip()
    resultados = []
    if q:
        from asistente.herramientas import buscar_manual
        resultados = [r for r in buscar_manual(q, maximo=8) if r.get("seccion")]
    if not capitulo and not q:
        capitulo = caps[0][0] if caps else None
    contenido = ""
    if capitulo:
        archivo = BASE / f"{capitulo}.md"
        if not archivo.exists() or archivo.parent != BASE:
            raise Http404
        contenido = mark_safe(_html(archivo.read_text(encoding="utf-8")))
    return render(request, "core/ayuda.html", {"caps": caps, "capitulo": capitulo, "contenido": contenido, "q": q,
                                               "resultados": resultados})


@login_required
def pantalla(request):
    """Panel «Ayuda» de cada pantalla: qué es, pasos, qué cuidar, avisos del sistema y lo que permite su rol."""
    from django.urls import Resolver404, resolve

    from . import diagnostico, guias
    from .alcance import es_administrador, limites

    def enlace(url):
        try:
            resolve(url.split("?")[0])
            return url
        except Resolver404:
            return ""

    ruta = request.GET.get("ruta", "/")
    g = guias.para_ruta(ruta if ruta.startswith("/") else "/")
    capitulo, _, ancla = g["capitulo"].partition("#")
    roles = []
    for nombre in request.user.groups.values_list("name", flat=True):
        info = guias.ROLES.get(nombre)
        if info:
            roles.append({"nombre": nombre, "que": info["que"],
                          "pasos": [(t, enlace(u)) for t, u in info["pasos"]]})
        else:
            roles.append({"nombre": nombre, "que": "Rol creado por el administrador para su dependencia.", "pasos": []})
    alcance = []
    for tipo, ids in limites(request.user).items():
        modelo = {"rutas": "suscriptores.Ruta", "puntos": "recaudo.PuntoRecaudo", "bodegas": "almacen.Bodega",
                  "dependencias": "core.Dependencia"}.get(tipo)
        if modelo:
            from django.apps import apps
            nombres = [str(o) for o in apps.get_model(modelo).objects.filter(pk__in=ids)[:10]]
            alcance.append((tipo, nombres))
    perfil = getattr(request.user, "perfil", None)
    return render(request, "core/_ayuda_pantalla.html", {
        "g": g, "capitulo": capitulo if (BASE / f"{capitulo}.md").exists() else "", "ancla": ancla,
        "avisos": [dict(a, url=enlace(a["url"]) if a["url"] else "") for a in diagnostico.para_modulo(request.user, g["modulo"])],
        "roles": roles, "admin": es_administrador(request.user), "alcance": alcance,
        "dependencia": getattr(perfil, "dependencia", None)})
