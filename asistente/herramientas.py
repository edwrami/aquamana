"""Herramientas de solo lectura que el asistente puede usar. Todo pasa por el ORM de Django y respeta los permisos
de ver de cada usuario: el modelo nunca escribe SQL ni ve tablas a las que el usuario no tiene acceso."""
import datetime
import decimal
import json
import re
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.db import models
from django.db.models import Avg, Count, Max, Min, Q, Sum

APPS = ["suscriptores", "tarifas", "lecturas", "facturacion", "recaudo", "cartera", "pqr", "aseo", "operaciones",
        "almacen", "tesoreria", "presupuesto", "contabilidad", "documental", "nomina", "coactivo", "tributos",
        "planeacion", "core"]
OCULTOS = {"password", "token", "key", "secreto"}
OPERADORES = {"igual": "exact", "contiene": "icontains", "empieza": "istartswith", "mayor": "gt", "mayor_igual": "gte",
              "menor": "lt", "menor_igual": "lte", "en": "in", "vacio": "isnull", "año": "year", "mes": "month",
              "fecha": "date"}
AGREGADOS = {"contar": Count, "sumar": Sum, "promedio": Avg, "minimo": Min, "maximo": Max}
LIMITE = 200


class ErrorConsulta(Exception):
    pass


def _clave(m):
    return f"{m._meta.app_label}.{m._meta.model_name}"


def tablas_permitidas(usuario):
    res = {}
    for app in APPS:
        try:
            cfg = apps.get_app_config(app)
        except LookupError:
            continue
        for m in cfg.get_models():
            if usuario.has_perm(f"{app}.view_{m._meta.model_name}"):
                res[_clave(m)] = m
    return res


def _resolver(usuario, tabla):
    """Acepta 'app.modelo', 'modelo', el nombre en plural o en español; si no existe sugiere las más parecidas."""
    import difflib
    permitidas = tablas_permitidas(usuario)
    t = (tabla or "").strip().lower()
    if t in permitidas:
        return t, permitidas[t]
    for k, m in permitidas.items():
        nombres = {m._meta.model_name, str(m._meta.verbose_name).lower(), str(m._meta.verbose_name_plural).lower(),
                   m._meta.db_table}
        if t in nombres or k.endswith("." + t):
            return k, m
    sugerencias = difflib.get_close_matches(t, list(permitidas) + [k.split(".")[1] for k in permitidas], n=3,
                                            cutoff=0.5)
    raise ErrorConsulta(f"La tabla '{tabla}' no existe o no tiene permiso. Use el nombre completo 'app.modelo'"
                        + (f"; quizá: {', '.join(sugerencias)}" if sugerencias else "") + ".")


def listar_tablas(usuario):
    return [{"tabla": k, "nombre": str(m._meta.verbose_name_plural)} for k, m in sorted(tablas_permitidas(usuario).items())]


def describir_tabla(usuario, tabla):
    tabla, m = _resolver(usuario, tabla)
    campos = []
    for f in m._meta.get_fields():
        if f.auto_created and not f.concrete:
            continue
        if any(o in f.name for o in OCULTOS):
            continue
        d = {"campo": f.name, "descripcion": str(getattr(f, "verbose_name", f.name)), "tipo": f.get_internal_type()}
        if getattr(f, "choices", None):
            d["valores"] = {str(k): str(v) for k, v in f.choices}
        if f.is_relation and f.related_model:
            d["relaciona_con"] = _clave(f.related_model)
        campos.append(d)
    return {"tabla": tabla, "nombre": str(m._meta.verbose_name_plural), "campos": campos,
            "propiedades_calculadas": [n for n in ("saldo", "total", "valor_en_libros", "definitiva", "neto")
                                       if isinstance(getattr(m, n, None), property)]}


def _validar_ruta(usuario, modelo, ruta):
    """Valida 'campo__relacion__campo[__transform]' y que el usuario pueda ver cada tabla que atraviesa."""
    permitidas = tablas_permitidas(usuario).values()
    partes = ruta.split("__")
    m = modelo
    for i, p in enumerate(partes):
        if any(o in p for o in OCULTOS):
            raise ErrorConsulta(f"Campo no permitido: {ruta}")
        if p in ("year", "month", "day", "date") and i == len(partes) - 1:
            return
        try:
            f = m._meta.get_field(p)
        except Exception:
            raise ErrorConsulta(f"El campo '{p}' no existe en {_clave(m)}. Use describir_tabla.")
        if f.is_relation and f.related_model:
            if i < len(partes) - 1:
                m = f.related_model
                if m not in permitidas and m._meta.app_label != "auth":
                    raise ErrorConsulta(f"No tiene permiso para consultar {_clave(m)}.")
        elif i < len(partes) - 1 and partes[i + 1] not in ("year", "month", "day", "date"):
            raise ErrorConsulta(f"'{p}' no es una relación en {_clave(m)}.")


def _json(v):
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()
    return v


def consultar(usuario, tabla, filtros=None, campos=None, agrupar_por=None, agregados=None, orden=None, limite=50):
    tabla, m = _resolver(usuario, tabla)
    from core.alcance import aplicar
    qs = aplicar(m._default_manager.all(), usuario)
    if tabla in ("documental.radicado", "documental.expediente"):
        from documental.views import filtrar_dependencia
        qs = filtrar_dependencia(qs, usuario)
    cond = Q()
    for f in filtros or []:
        campo, op, valor = f.get("campo", ""), f.get("operador", "igual"), f.get("valor")
        _validar_ruta(usuario, m, campo)
        if op not in OPERADORES:
            raise ErrorConsulta(f"Operador no permitido: {op}. Use uno de {list(OPERADORES)}")
        lookup = OPERADORES[op]
        if lookup in ("year", "month"):
            cond &= Q(**{f"{campo}__{lookup}": int(valor)})
        elif lookup == "date":
            cond &= Q(**{f"{campo}__date": valor})
        else:
            cond &= Q(**{f"{campo}__{lookup}": valor})
    qs = qs.filter(cond)
    limite = max(1, min(int(limite or 50), LIMITE))
    normal = []
    for a in agregados or []:  # tolera 'count(*)', 'sum(valor)' o {'funcion': ...}
        if isinstance(a, str):
            m_ = re.match(r"\s*(\w+)\s*\(\s*([\w*]*)\s*\)", a)
            fn, campo = (m_.group(1).lower(), m_.group(2)) if m_ else (a.lower(), "")
            fn = {"count": "contar", "sum": "sumar", "avg": "promedio", "min": "minimo", "max": "maximo"}.get(fn, fn)
            normal.append({"funcion": fn, "campo": "" if campo in ("*", "") else campo})
        else:
            normal.append(a)
    agregados = normal
    if agregados:
        expr = {}
        for a in agregados:
            fn, campo = a.get("funcion"), a.get("campo") or "pk"
            if fn not in AGREGADOS:
                raise ErrorConsulta(f"Agregado no permitido: {fn}")
            if campo != "pk":
                _validar_ruta(usuario, m, campo)
            expr[fn if campo == "pk" else f"{fn}_{campo}".replace("__", "_")] = AGREGADOS[fn](campo)
        if agrupar_por:
            for g in agrupar_por:
                _validar_ruta(usuario, m, g)
            filas = list(qs.values(*agrupar_por).annotate(**expr).order_by(*(orden or [f"-{list(expr)[0]}"]))[:limite])
        else:
            filas = [qs.aggregate(**expr)]
    else:
        campos = campos or [f.name for f in m._meta.concrete_fields if not f.is_relation][:8]
        for c in campos:
            _validar_ruta(usuario, m, c)
        for o in orden or []:
            _validar_ruta(usuario, m, o.lstrip("-"))
        filas = list(qs.order_by(*(orden or ["-pk"])).values(*campos)[:limite])
    total = qs.count()
    return {"total_registros": total, "filas": [{k: _json(v) for k, v in f.items()} for f in filas],
            "mostradas": len(filas)}


def _secciones():
    base = Path(settings.BASE_DIR) / "docs" / "manual"
    for archivo in sorted(base.glob("*.md")):
        texto = archivo.read_text(encoding="utf-8")
        for bloque in re.split(r"(?m)^(?=## )", texto):
            if bloque.strip():
                titulo = bloque.strip().splitlines()[0].lstrip("# ").strip()
                yield archivo.stem, titulo, bloque.strip()


def buscar_manual(texto, maximo=4):
    palabras = [p for p in re.findall(r"\w+", texto.lower()) if len(p) > 2]
    puntajes = []
    for modulo, titulo, bloque in _secciones():
        b = bloque.lower()
        p = sum(b.count(w) for w in palabras) + 3 * sum(titulo.lower().count(w) for w in palabras)
        if p:
            puntajes.append((p, modulo, titulo, bloque))
    puntajes.sort(reverse=True)
    return [{"modulo": m, "seccion": t, "texto": b[:3000]} for _, m, t, b in puntajes[:maximo]] or \
        [{"texto": "No se encontró en el manual."}]


HERRAMIENTAS = [
    {"name": "describir_tabla", "description": "Devuelve los campos, tipos, valores posibles y relaciones de una tabla. "
     "Úsela antes de consultar una tabla que no conoce.",
     "input_schema": {"type": "object", "properties": {"tabla": {"type": "string", "description": "app.modelo"}},
                      "required": ["tabla"]}},
    {"name": "consultar", "description": "Consulta de solo lectura sobre una tabla del sistema. Puede filtrar, elegir "
     "campos (con relaciones usando __, ej. suscriptor__nombre), agrupar y calcular contar/sumar/promedio/minimo/maximo.",
     "input_schema": {"type": "object", "properties": {
         "tabla": {"type": "string"},
         "filtros": {"type": "array", "items": {"type": "object", "properties": {
             "campo": {"type": "string"}, "operador": {"type": "string", "enum": list(OPERADORES)},
             "valor": {}}, "required": ["campo", "operador", "valor"]}},
         "campos": {"type": "array", "items": {"type": "string"}},
         "agrupar_por": {"type": "array", "items": {"type": "string"}},
         "agregados": {"type": "array", "items": {"type": "object", "properties": {
             "funcion": {"type": "string", "enum": list(AGREGADOS)}, "campo": {"type": "string"}},
             "required": ["funcion"]}},
         "orden": {"type": "array", "items": {"type": "string"}, "description": "campos; prefijo - para descendente"},
         "limite": {"type": "integer"}}, "required": ["tabla"]}},
    {"name": "buscar_manual", "description": "Busca en el manual de usuario de SIAA cómo se hace un proceso, dónde "
     "está una opción del menú o qué norma aplica.",
     "input_schema": {"type": "object", "properties": {"texto": {"type": "string"}}, "required": ["texto"]}},
]


def ejecutar(usuario, nombre, entrada):
    if nombre == "describir_tabla":
        return describir_tabla(usuario, entrada.get("tabla", ""))
    if nombre == "consultar":
        return consultar(usuario, **{k: v for k, v in entrada.items() if k in (
            "tabla", "filtros", "campos", "agrupar_por", "agregados", "orden", "limite")})
    if nombre == "buscar_manual":
        return buscar_manual(entrada.get("texto", ""))
    raise ErrorConsulta(f"Herramienta desconocida: {nombre}")


def resultado_texto(r):
    return json.dumps(r, ensure_ascii=False, default=str)[:30000]
