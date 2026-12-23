"""API de la app Android: una sola ventana de ingreso para ciudadanos, conductores y empleados.

Al ingresar, la app recibe un token (la sesión del teléfono, que no vence hasta «Cerrar sesión») y una dirección de
entrada de un solo uso que abre la parte web ya con la sesión iniciada. Conductores y empleados además transmiten
su ubicación aunque la app esté cerrada. Solo hay un usuario por teléfono: al ingresar otro, el anterior se cierra; y un
conductor o empleado solo transmite desde un teléfono a la vez.

    POST /recoleccion/api/movil/ingresar/   {"documento", "password", "dispositivo"}
         -> {"token", "tipo": "CONDUCTOR"|"EMPLEADO", "nombre", "intervalo", "vehiculo": {...}|null}
    GET  /recoleccion/api/movil/estado/      (Authorization: Bearer <token>) -> mismo resumen; 401 si ya no puede
    POST /recoleccion/api/movil/ubicaciones/ {"puntos": [{"lat", "lng", "t" (ISO o milisegundos)}, ...]}
    POST /recoleccion/api/movil/salir/

Solo entran cuentas de tipo conductor o empleado de campo creadas por el administrador en SIAA, activas y con su
clave. El conductor transmite como el camión que el administrador le asignó; el empleado, como él mismo.
"""
import datetime
import hashlib
import json
import secrets

from django.contrib.auth import authenticate
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import push
from .models import TokenMovil, UbicacionEmpleado, UbicacionVehiculo, Vehiculo

MAX_PUNTOS = 500  # por envío (lo que se acumuló sin señal se sube por partes)
INTERVALO = {"CONDUCTOR": 7, "EMPLEADO": 10}


def _resumen(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _json(request):
    try:
        return json.loads(request.body or "{}")
    except ValueError:
        return {}


def _vehiculo(usuario):
    return Vehiculo.objects.filter(conductor=usuario, activo=True).order_by("placa").first()


def _cuenta(usuario):
    """(perfil, error) para ingresar a la app: cualquier cuenta de recolección activa."""
    p = getattr(usuario, "recoleccion", None)
    if not usuario.is_active or p is None:
        return None, "Esta cuenta no puede ingresar a la app de recolección."
    return p, None


def _puede(usuario):
    """(perfil, error) para transmitir ubicación: conductores con camión activo y empleados con rastreo activo."""
    p = getattr(usuario, "recoleccion", None)
    if not usuario.is_active or p is None or p.tipo not in ("CONDUCTOR", "EMPLEADO"):
        return None, "Esta cuenta no es de conductor ni de empleado de campo."
    if p.tipo == "CONDUCTOR" and not _vehiculo(usuario):
        return None, "El administrador aún no le ha asignado un camión."
    if p.tipo == "EMPLEADO" and not p.rastrear:
        return None, "El administrador desactivó el registro de su ubicación."
    return p, None


def entrada(usuario):
    """Dirección de un solo uso (vence en 2 minutos) que abre la parte web con la sesión iniciada."""
    from django.core import signing
    firma = signing.TimestampSigner(salt="recoleccion-entrada").sign(f"{usuario.pk}:{secrets.token_urlsafe(8)}")
    return f"/recoleccion/entrar/{firma}/"


def _datos(usuario, p):
    v = _vehiculo(usuario) if p.tipo == "CONDUCTOR" else None
    _, motivo = _puede(usuario) if p.tipo in ("CONDUCTOR", "EMPLEADO") else (None, "")
    return {"tipo": p.tipo, "nombre": p.nombre, "documento": p.documento, "intervalo": INTERVALO.get(p.tipo, 10),
            "transmite": p.tipo in ("CONDUCTOR", "EMPLEADO") and not motivo, "motivo": motivo or "",
            "vehiculo": {"id": v.id, "placa": v.placa, "marca": v.marca, "modelo": v.modelo} if v else None,
            "entrada": entrada(usuario)}


def _autenticado(request):
    cab = request.headers.get("Authorization", "")
    if not cab.startswith("Bearer "):
        return None, None
    t = TokenMovil.objects.select_related("usuario__recoleccion").filter(
        resumen=_resumen(cab[7:].strip()), activo=True).first()
    if not t:
        return None, None
    TokenMovil.objects.filter(pk=t.pk).update(ultimo_uso=timezone.now())
    return t, t.usuario


def _no_autorizado(mensaje="Sesión vencida: ingrese de nuevo."):
    return JsonResponse({"error": mensaje}, status=401)


@csrf_exempt  # API con token (sin cookies): la protección CSRF no aplica
@require_POST
def ingresar(request):
    d = _json(request)
    doc, clave = str(d.get("documento") or "").strip(), str(d.get("password") or "")
    u = authenticate(request, username=doc, password=clave) if doc and clave else None
    if u is None:
        return JsonResponse({"error": "Documento o contraseña incorrectos."}, status=400)
    p, error = _cuenta(u)
    if error:
        return JsonResponse({"error": error}, status=403)
    equipo = str(d.get("equipo") or "")[:64]
    if equipo:  # un solo usuario por teléfono
        TokenMovil.objects.filter(equipo=equipo, activo=True).exclude(usuario=u).update(activo=False)
    if p.tipo in ("CONDUCTOR", "EMPLEADO"):  # transmite desde un solo teléfono a la vez
        TokenMovil.objects.filter(usuario=u, activo=True).exclude(equipo=equipo).update(activo=False)
    token = secrets.token_urlsafe(32)
    TokenMovil.objects.create(usuario=u, resumen=_resumen(token), equipo=equipo,
                              dispositivo=str(d.get("dispositivo") or "")[:120])
    return JsonResponse({"token": token, **_datos(u, p)})


@csrf_exempt
@require_GET
def estado(request):
    t, u = _autenticado(request)
    if not u:
        return _no_autorizado("Su sesión se cerró (pudo ingresar otra persona en este teléfono o en otro). "
                              "Ingrese de nuevo.")
    p, error = _cuenta(u)
    if error:
        return _no_autorizado(error)
    return JsonResponse(_datos(u, p))


def _hora(valor, ahora):
    if isinstance(valor, (int, float)):
        t = datetime.datetime.fromtimestamp(valor / 1000, tz=datetime.timezone.utc)
    else:
        t = parse_datetime(str(valor or "")) or ahora
        if timezone.is_naive(t):
            t = timezone.make_aware(t, timezone.get_current_timezone())
    # puntos del futuro (reloj del celular adelantado) o de hace más de 3 días: se usa la hora de llegada
    return ahora if t > ahora + datetime.timedelta(minutes=5) or t < ahora - datetime.timedelta(days=3) else t


@csrf_exempt
@require_POST
def ubicaciones(request):
    t, u = _autenticado(request)
    if not u:
        return _no_autorizado()
    p, error = _puede(u)
    if error:
        return _no_autorizado(error)
    puntos = _json(request).get("puntos") or []
    if not isinstance(puntos, list):
        return JsonResponse({"error": "Formato inválido"}, status=400)
    ahora, validos = timezone.now(), []
    for x in puntos[:MAX_PUNTOS]:
        try:
            lat, lng = float(x["lat"]), float(x["lng"])
        except (KeyError, TypeError, ValueError):
            continue
        if -90 <= lat <= 90 and -180 <= lng <= 180:
            validos.append((lat, lng, _hora(x.get("t"), ahora)))
    if p.tipo == "CONDUCTOR":
        v = _vehiculo(u)
        UbicacionVehiculo.objects.bulk_create([UbicacionVehiculo(vehiculo=v, latitud=a, longitud=b, timestamp=h)
                                               for a, b, h in validos])
        reciente = max(validos, key=lambda x: x[2]) if validos else None
        if reciente and reciente[2] > ahora - datetime.timedelta(minutes=2):  # solo avisa con la posición actual
            push.avisar_cercanos(v, reciente[0], reciente[1])
    else:
        UbicacionEmpleado.objects.bulk_create([UbicacionEmpleado(perfil=p, latitud=a, longitud=b, timestamp=h)
                                               for a, b, h in validos])
    return JsonResponse({"recibidos": len(validos), "descartados": min(len(puntos), MAX_PUNTOS) - len(validos)})


@csrf_exempt
@require_POST
def salir(request):
    t, u = _autenticado(request)
    if t:
        TokenMovil.objects.filter(pk=t.pk).update(activo=False)
    return JsonResponse({"status": "ok"})
