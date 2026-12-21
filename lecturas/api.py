"""API JSON para la toma de lecturas desde la app móvil (compatible con el formato de Aquamana)."""
import json
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from suscriptores.models import Suscriptor

from .models import Lectura, Periodo
from .services import lectura_anterior


def requiere_token(vista):
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        token = settings.API_TOKEN
        if token:
            enviado = request.headers.get("Authorization", "").replace("Token ", "").replace("Bearer ", "")
            if enviado != token:
                return JsonResponse({"error": "Token inválido"}, status=401)
        return vista(request, *args, **kwargs)
    return envoltura


def _periodo(request, datos=None):
    codigo = (datos or {}).get("periodo") or request.GET.get("periodo")
    if codigo:
        try:
            anio, mes = str(codigo).split("-")
            return Periodo.objects.get(anio=int(anio), mes=int(mes))
        except (ValueError, Periodo.DoesNotExist):
            return None
    return Periodo.abierto()


@csrf_exempt
@requiere_token
@require_http_methods(["GET"])
def suscriptores(request):
    periodo = Periodo.abierto()
    qs = Suscriptor.objects.filter(estado__in=Suscriptor.ESTADOS_FACTURABLES).select_related("ruta")
    if request.GET.get("ruta"):
        qs = qs.filter(ruta__codigo=request.GET["ruta"])
    datos = []
    for s in qs.order_by("ruta__codigo", "orden_ruta"):
        datos.append({
            "id": s.codigo, "nombre": s.nombre, "direccion": s.direccion, "ruta": s.ruta.codigo,
            "medidor": s.medidor_activo.serial if s.medidor_activo else None,
            "lectura_anterior": lectura_anterior(s, periodo) if periodo else None,
            "latitud": float(s.latitud) if s.latitud else None,
            "longitud": float(s.longitud) if s.longitud else None,
        })
    return JsonResponse(datos, safe=False)


@csrf_exempt
@requiere_token
@require_http_methods(["GET", "POST"])
def lecturas(request):
    if request.method == "GET":
        periodo = _periodo(request)
        qs = Lectura.objects.filter(periodo=periodo).select_related("suscriptor") if periodo else []
        return JsonResponse([{
            "id": l.pk, "suscriptor_id": l.suscriptor.codigo, "periodo": str(l.periodo),
            "lectura_anterior": l.lectura_anterior, "lectura_actual": l.lectura_actual,
            "consumo": l.consumo_facturado, "novedad": l.novedad,
        } for l in qs], safe=False)

    try:
        datos = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "JSON inválido"}, status=400)
    codigo = datos.get("suscriptor_id") or datos.get("suscriptor") or datos.get("id_suscriptor")
    s = Suscriptor.objects.filter(codigo=codigo).first()
    if not s:
        return JsonResponse({"error": f"Suscriptor '{codigo}' no existe"}, status=404)
    periodo = _periodo(request, datos)
    if not periodo or periodo.estado != Periodo.ABIERTO:
        return JsonResponse({"error": "No hay periodo abierto para lecturas"}, status=400)
    valor = datos.get("lectura_actual", datos.get("lectura"))
    novedad = datos.get("novedad", "NORMAL")
    if novedad not in dict(Lectura.NOVEDADES):
        novedad = "NORMAL"
    try:
        valor = int(valor) if valor not in (None, "") else None
        lat = Decimal(str(datos["latitud"])) if datos.get("latitud") is not None else None
        lon = Decimal(str(datos["longitud"])) if datos.get("longitud") is not None else None
    except (ValueError, InvalidOperation):
        return JsonResponse({"error": "Valores numéricos inválidos"}, status=400)
    if valor is None and novedad not in Lectura.NOVEDADES_SIN_LECTURA:
        return JsonResponse({"error": "Falta lectura_actual"}, status=400)

    lec, creada = Lectura.objects.get_or_create(periodo=periodo, suscriptor=s, defaults={"lectura_actual": valor})
    lec.lectura_actual, lec.novedad = valor, novedad
    lec.latitud, lec.longitud = lat, lon
    lec.observacion = datos.get("observacion", lec.observacion)
    lec.save()
    return JsonResponse({
        "id": lec.pk, "suscriptor_id": s.codigo, "periodo": str(periodo),
        "lectura_anterior": lec.lectura_anterior, "lectura_actual": lec.lectura_actual,
        "consumo": lec.consumo_facturado, "requiere_critica": lec.requiere_critica,
    }, status=201 if creada else 200)
