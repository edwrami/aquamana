import os

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.shortcuts import redirect, render

from core.entorno import poner
from core.forms import BaseForm


class ConfigIAForm(BaseForm):
    proveedor = forms.ChoiceField(choices=[("auto", "Automático: Claude con internet, modelo local sin internet"),
                                           ("claude", "Solo Claude (requiere internet y pago)"),
                                           ("ollama", "Solo modelo local (gratis, menos preciso)")],
                                  label="¿Qué asistente usar?")
    clave = forms.CharField(label="Clave de API de Anthropic", required=False, widget=forms.PasswordInput,
                            help_text="Empieza por sk-ant-. Déjela vacía para conservar la actual.")
    modelo = forms.CharField(label="Modelo de Claude", initial="claude-opus-5-5")
    esfuerzo = forms.ChoiceField(choices=[("low", "Bajo (más barato)"), ("medium", "Medio (recomendado)"),
                                          ("high", "Alto (más preciso y más costoso)")])
    ollama_url = forms.CharField(label="Dirección de Ollama", initial="http://127.0.0.1:11434")
    ollama_modelo = forms.CharField(label="Modelo local", initial="qwen2.5:7b",
                                    help_text="Recomendado: qwen2.5:7b (necesita unos 5 GB de disco y 8 GB de memoria).")
    descargar = forms.BooleanField(label="Descargar ahora el modelo local (tarda varios minutos, requiere internet)",
                                   required=False)


@user_passes_test(lambda u: u.is_superuser)
def configurar(request):
    inicial = {"proveedor": os.environ.get("SIAA_IA_PROVEEDOR", "auto"),
               "modelo": os.environ.get("SIAA_IA_MODELO", "claude-opus-5-5"),
               "esfuerzo": os.environ.get("SIAA_IA_ESFUERZO", "medium"),
               "ollama_url": os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"),
               "ollama_modelo": os.environ.get("OLLAMA_MODELO", "qwen2.5-coder:3b")}
    form = ConfigIAForm(request.POST or None, initial=inicial)
    estado = {}
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        valores = {"SIAA_IA_PROVEEDOR": d["proveedor"], "SIAA_IA_MODELO": d["modelo"].strip(),
                   "SIAA_IA_ESFUERZO": d["esfuerzo"], "OLLAMA_URL": d["ollama_url"].strip(),
                   "OLLAMA_MODELO": d["ollama_modelo"].strip()}
        if d["clave"].strip():
            valores["ANTHROPIC_API_KEY"] = d["clave"].strip()
        poner(valores)
        messages.success(request, "Configuración guardada.")
        if d.get("descargar"):
            import threading

            import requests
            threading.Thread(target=lambda: requests.post(d["ollama_url"].rstrip("/") + "/api/pull", json={
                "name": d["ollama_modelo"].strip(), "stream": False}, timeout=7200), daemon=True).start()
            messages.info(request, "Descargando el modelo local en segundo plano. En unos minutos estará disponible.")
        if request.POST.get("probar"):
            estado = probar()
            (messages.success if estado.get("claude_ok") or estado.get("ollama_ok") else messages.error)(
                request, estado["mensaje"])
        return redirect("asistente:configurar")
    return render(request, "asistente/configurar.html", {"form": form,
                                                         "tiene_clave": bool(os.environ.get("ANTHROPIC_API_KEY"))})


def probar():
    """Verifica la clave consultando la lista de modelos (no consume tokens ni tiene costo) y el modelo local."""
    from . import ia
    partes, r = [], {}
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            import anthropic
            anthropic.Anthropic().models.retrieve(os.environ.get("SIAA_IA_MODELO", "claude-opus-5-5"))
            r["claude_ok"] = True
            partes.append("Claude: conexión correcta.")
        except Exception as e:  # noqa: BLE001
            partes.append(f"Claude: no se pudo conectar ({e.__class__.__name__}: {str(e)[:150]}).")
    else:
        partes.append("Claude: no hay clave configurada.")
    r["ollama_ok"] = ia.ollama_disponible()
    partes.append("Modelo local: disponible." if r["ollama_ok"] else "Modelo local: Ollama no está en ejecución.")
    r["mensaje"] = " ".join(partes)
    return r
