"""Motor del asistente: Claude (Anthropic) con internet, u Ollama local sin internet. Se configura en .env:

    SIAA_IA_PROVEEDOR = auto | claude | ollama     (auto: Claude si hay clave y conexión; si no, Ollama)
    ANTHROPIC_API_KEY = ...                         (clave de la consola de Anthropic)
    SIAA_IA_MODELO    = claude-opus-5-5
    SIAA_IA_ESFUERZO  = low | medium | high
    OLLAMA_URL        = http://127.0.0.1:11434
    OLLAMA_MODELO     = qwen2.5-coder:3b
"""
import json
import logging
import os

import requests

from . import herramientas as H

log = logging.getLogger("siaa.asistente")
MAX_PASOS = 12


def _sistema(usuario, empresa):
    perfil = getattr(usuario, "perfil", None)
    dep = perfil.dependencia.nombre if perfil and perfil.dependencia else "sin dependencia"
    tablas = "\n".join(f"- {t['tabla']}: {t['nombre']}" for t in H.listar_tablas(usuario))
    return f"""Eres el asistente de SIAA, el sistema de {empresa.nombre} (empresa de servicios públicos de acueducto,
alcantarillado y aseo en Colombia; naturaleza {empresa.get_naturaleza_display()}, marco contable
{empresa.get_marco_contable_display()}). Respondes en español claro a funcionarios de la empresa.

El usuario es {usuario.get_full_name() or usuario.username}, de la dependencia «{dep}». Solo puede consultar estas
tablas (las demás no existen para él):
{tablas}

Cómo trabajar:
- Para preguntas sobre datos (cuánto, cuántos, quiénes, listados, totales) usa las herramientas. Si no conoces los
  campos de una tabla, llama primero a describir_tabla. Nunca inventes cifras: todo número que des debe salir de una
  consulta. Excluye registros anulados (estado ANULADA / ANULADO) salvo que pidan lo contrario.
- Para preguntas de cómo hacer algo, dónde está una opción o qué norma aplica, usa buscar_manual y explica los pasos
  con la ruta del menú.
- Si la información pedida está en una tabla que el usuario no puede ver, dile que su rol no tiene acceso.
- Presenta listas o totales en tablas Markdown breves, con valores en pesos con separador de miles. Indica el filtro
  que aplicaste (periodo, estado) para que el usuario pueda verificarlo.
- Eres de solo consulta: no puedes crear, modificar ni anular nada; si te lo piden, explica cómo hacerlo en SIAA."""


def _ejecutar(usuario, nombre, entrada, registro):
    try:
        r = H.ejecutar(usuario, nombre, entrada)
        registro.append({"herramienta": nombre, "entrada": entrada,
                         "filas": r.get("mostradas") if isinstance(r, dict) else None})
        return H.resultado_texto(r), False, r
    except (H.ErrorConsulta, Exception) as e:  # noqa: BLE001 — el error vuelve al modelo para que corrija
        registro.append({"herramienta": nombre, "entrada": entrada, "error": str(e)})
        return f"Error: {e}", True, None


# ------------------------------------------------------------------------------------------------ Claude
def _claude(usuario, empresa, historial, pregunta, registro):
    import anthropic

    client = anthropic.Anthropic()
    modelo = os.environ.get("SIAA_IA_MODELO", "claude-opus-5-5")
    esfuerzo = os.environ.get("SIAA_IA_ESFUERZO", "medium")
    sistema = [{"type": "text", "text": _sistema(usuario, empresa), "cache_control": {"type": "ephemeral"}}]
    mensajes = list(historial) + [{"role": "user", "content": pregunta}]
    tokens = [0, 0]
    ultima_tabla = None
    for _ in range(MAX_PASOS):
        params = dict(model=modelo, max_tokens=16000, system=sistema, tools=H.HERRAMIENTAS, messages=mensajes,
                      output_config={"effort": esfuerzo})
        try:  # respaldo automático del servidor si el modelo declina por sus filtros de seguridad
            resp = client.beta.messages.create(**params, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        except TypeError:  # SDK sin soporte para fallbacks
            resp = client.messages.create(**params)
        tokens[0] += resp.usage.input_tokens or 0
        tokens[1] += resp.usage.output_tokens or 0
        if resp.stop_reason == "refusal":
            return "No puedo ayudar con esa solicitud.", mensajes, tokens, ultima_tabla
        mensajes.append({"role": "assistant", "content": [b.to_dict() for b in resp.content]})
        if resp.stop_reason == "pause_turn":
            continue
        usos = [b for b in resp.content if b.type == "tool_use"]
        if not usos:
            texto = "\n".join(b.text for b in resp.content if b.type == "text").strip()
            return texto or "(sin respuesta)", mensajes, tokens, ultima_tabla
        resultados = []
        for b in usos:
            contenido, es_error, crudo = _ejecutar(usuario, b.name, b.input, registro)
            if crudo and isinstance(crudo, dict) and crudo.get("filas"):
                ultima_tabla = crudo
            resultados.append({"type": "tool_result", "tool_use_id": b.id, "content": contenido,
                               **({"is_error": True} if es_error else {})})
        mensajes.append({"role": "user", "content": resultados})
    return "La consulta requirió demasiados pasos; intente una pregunta más concreta.", mensajes, tokens, ultima_tabla


# ------------------------------------------------------------------------------------------------ Ollama
def _ollama(usuario, empresa, historial, pregunta, registro):
    url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    modelo = os.environ.get("OLLAMA_MODELO", "qwen2.5-coder:3b")
    tools = [{"type": "function", "function": {"name": h["name"], "description": h["description"],
                                               "parameters": h["input_schema"]}} for h in H.HERRAMIENTAS]
    textos = [m for m in historial if isinstance(m.get("content"), str)]
    mensajes = [{"role": "system", "content": _sistema(usuario, empresa)}] + textos + \
        [{"role": "user", "content": pregunta}]
    ultima_tabla = None
    for _ in range(6):
        r = requests.post(f"{url}/api/chat", json={"model": modelo, "messages": mensajes, "tools": tools,
                                                    "stream": False, "options": {"temperature": 0.1}}, timeout=300)
        r.raise_for_status()
        msg = r.json()["message"]
        mensajes.append(msg)
        llamadas = msg.get("tool_calls") or []
        if not llamadas:
            return (msg.get("content") or "").strip() or "(sin respuesta)", mensajes, [0, 0], ultima_tabla
        for ll in llamadas:
            f = ll.get("function", {})
            args = f.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            contenido, _, crudo = _ejecutar(usuario, f.get("name", ""), args, registro)
            if crudo and isinstance(crudo, dict) and crudo.get("filas"):
                ultima_tabla = crudo
            mensajes.append({"role": "tool", "content": contenido, "tool_name": f.get("name", "")})
    return _resumen(ultima_tabla), mensajes, [0, 0], ultima_tabla


def _resumen(tabla):
    """Respuesta de respaldo cuando el modelo local no logra redactar: muestra el último resultado válido."""
    if not tabla:
        return "No logré responder esa pregunta con el modelo local. Intente con una pregunta más concreta."
    filas = tabla.get("filas", [])[:20]
    if not filas:
        return f"La consulta no encontró registros (total: {tabla.get('total_registros', 0)})."
    cols = list(filas[0])
    lineas = ["Resultado de la consulta:", "", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lineas += ["| " + " | ".join(str(f.get(c, "")) for c in cols) + " |" for f in filas]
    if tabla.get("total_registros", 0) > len(filas) and len(cols) > 1:
        lineas.append(f"\nSe muestran {len(filas)} de {tabla['total_registros']} registros.")
    return "\n".join(lineas)


def ollama_disponible():
    try:
        return requests.get(os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/tags", timeout=2).ok
    except requests.RequestException:
        return False


def claude_configurado():
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def preguntar(usuario, empresa, historial, pregunta):
    """Devuelve (respuesta, historial_nuevo, proveedor, registro_consultas, tokens, ultima_tabla)."""
    proveedor = os.environ.get("SIAA_IA_PROVEEDOR", "auto")
    registro = []
    if proveedor in ("auto", "claude") and claude_configurado():
        import anthropic
        try:
            texto, hist, tokens, tabla = _claude(usuario, empresa, historial.get("claude", []), pregunta, registro)
            # el historial no se recorta (la API valida que no se edite): al crecer, la conversación se reinicia
            historial = {**historial, "claude": hist if len(hist) <= 60 else []}
            return texto, historial, "Claude", registro, tokens, tabla
        except anthropic.APIConnectionError:
            if proveedor == "claude" or not ollama_disponible():
                raise
            log.warning("Sin conexión con Claude: se usa el modelo local")
    if proveedor in ("auto", "ollama"):
        if not ollama_disponible():
            raise RuntimeError("No hay asistente disponible: configure ANTHROPIC_API_KEY o inicie Ollama en el "
                               "servidor.")
        texto, hist, tokens, tabla = _ollama(usuario, empresa, historial.get("ollama", []), pregunta, registro)
        historial = {**historial, "ollama": [m for m in hist if m.get("role") in ("user", "assistant")
                                             and isinstance(m.get("content"), str) and m.get("content")][-20:]}
        return texto, historial, "Ollama (local)", registro, tokens, tabla
    raise RuntimeError("Proveedor de IA no configurado (SIAA_IA_PROVEEDOR).")
