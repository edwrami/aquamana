from django.contrib.auth.decorators import login_required, permission_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from core.models import Empresa

from . import ia
from .models import ConsultaIA

EJEMPLOS = ["¿Cuánto se ha recaudado este mes?", "¿Cuáles son los 10 suscriptores con mayor deuda?",
            "¿Cuántas PQR están vencidas y de qué tipo?", "¿Cómo expido un CDP?",
            "¿Qué elementos del almacén están por debajo del mínimo?", "¿Cómo hago una conciliación bancaria?",
            "Total facturado por estrato en el último periodo", "¿Qué cuentas por pagar vencen esta semana?"]


@login_required
@permission_required("asistente.add_consultaia", raise_exception=True)
def chat(request):
    if request.GET.get("nueva"):
        request.session.pop("asistente", None)
        request.session.pop("asistente_mensajes", None)
    return render(request, "asistente/chat.html", {
        "mensajes": request.session.get("asistente_mensajes", []), "ejemplos": EJEMPLOS,
        "claude": ia.claude_configurado(), "ollama": ia.ollama_disponible()})


@login_required
@permission_required("asistente.add_consultaia", raise_exception=True)
@require_POST
def preguntar(request):
    pregunta = (request.POST.get("pregunta") or "").strip()[:2000]
    if not pregunta:
        return JsonResponse({"error": "Escriba una pregunta."}, status=400)
    registro = ConsultaIA(usuario=request.user, pregunta=pregunta)
    try:
        texto, hist, proveedor, consultas, tokens, tabla = ia.preguntar(
            request.user, Empresa.get(), request.session.get("asistente", {}), pregunta)
    except Exception as e:  # noqa: BLE001
        registro.error = str(e)[:2000]
        registro.save()
        return JsonResponse({"error": f"No fue posible responder: {e}"}, status=503)
    request.session["asistente"] = hist
    mensajes = request.session.get("asistente_mensajes", [])
    mensajes += [{"rol": "usuario", "texto": pregunta}, {"rol": "asistente", "texto": texto, "proveedor": proveedor}]
    request.session["asistente_mensajes"] = mensajes[-40:]
    registro.respuesta, registro.proveedor, registro.consultas = texto, proveedor, consultas
    registro.tokens_entrada, registro.tokens_salida = tokens
    registro.save()
    return JsonResponse({"respuesta": texto, "proveedor": proveedor, "consultas": consultas, "tabla": tabla})
