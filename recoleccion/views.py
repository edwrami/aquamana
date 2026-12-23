import json
from datetime import datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_POST

from . import push
from .forms import IngresoForm, RegistroForm
from .middleware import solo_recoleccion
from .models import (Comentario, Novedad, PerfilRecoleccion, SuscripcionPush, UbicacionCiudadano, UbicacionEmpleado,
                     UbicacionVehiculo, Vehiculo)

LOGIN = "/recoleccion/ingresar/"


# ---------------------------------------------------------------- utilidades
def perfil_de(usuario):
    return getattr(usuario, "recoleccion", None) if usuario.is_authenticated else None


def app_publica():
    """True en el servicio «solo recolección» (dirección pública del Recolector)."""
    return getattr(settings, "SIAA_SOLO_RECOLECCION", False)


def es_admin(usuario):
    """Administra la recolección, solo dentro de SIAA, quien tenga permiso de ver el historial."""
    return (not app_publica() and usuario.is_authenticated
            and usuario.has_perm("recoleccion.view_ubicacionvehiculo"))


def _solo_admin(request, permiso="recoleccion.view_ubicacionvehiculo"):
    if app_publica() or not request.user.has_perm(permiso):
        raise PermissionDenied


def _base(request):
    """Los administradores ven la pantalla dentro de SIAA; ciudadanos, conductores y empleados, en la app pública."""
    return "base.html" if es_admin(request.user) else "recoleccion/base.html"


def _fecha(val):
    if not val:
        return None
    val = val.strip()
    dt = parse_datetime(val) or (parse_datetime(val + "T00:00:00") if len(val) == 10 else None)
    if dt and timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _rango(qs, desde, hasta, exacto=None):
    td, th = _fecha(desde), _fecha(hasta)
    if hasta and th and len(hasta.strip()) == 10:
        th = th.replace(hour=23, minute=59, second=59, microsecond=999999)
    if td is None and th is None and exacto:
        ancla = _fecha(exacto)
        if ancla:
            td, th = ancla - timedelta(hours=1), ancla + timedelta(hours=1)
    if td:
        qs = qs.filter(timestamp__gte=td)
    if th:
        qs = qs.filter(timestamp__lte=th)
    return qs


def _punto(u):
    return {"id": u.pk, "latitud": u.latitud, "longitud": u.longitud,
            "timestamp": timezone.localtime(u.timestamp).isoformat()}


def _recorrido(rows, exacto=None):
    puntos = [_punto(u) for u in rows]
    cercano = None
    t = _fecha(exacto)
    if t and rows:
        cercano = _punto(min(rows, key=lambda u: abs((u.timestamp - t).total_seconds())))
    return JsonResponse({"recorrido": puntos, "punto_cercano_exacto": cercano, "total_puntos": len(puntos),
                         "hora_inicio": puntos[0]["timestamp"] if puntos else None,
                         "hora_fin": puntos[-1]["timestamp"] if puntos else None})


def _dia(qs, fecha):
    try:
        inicio = timezone.make_aware(datetime.strptime(fecha, "%Y-%m-%d"), timezone.get_current_timezone())
    except ValueError:
        return JsonResponse({"error": "Fecha inválida"}, status=400)
    return _recorrido(list(qs.filter(timestamp__gte=inicio, timestamp__lt=inicio + timedelta(days=1))
                           .order_by("timestamp", "pk")))


def _json(request):
    try:
        return json.loads(request.body or "{}")
    except ValueError:
        return {}


def _coordenadas(request):
    d = _json(request)
    try:
        lat, lng = float(d.get("latitud")), float(d.get("longitud"))
    except (TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    return lat, lng


def _excel(nombre, encabezados, filas):
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Ubicaciones"
    for col, h in enumerate(encabezados, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.font, c.alignment = Font(bold=True, color="FFFFFF"), Alignment(horizontal="center")
        c.fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        ws.column_dimensions[chr(64 + col)].width = 20
    for fila in filas:
        ws.append(fila)
    r = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    r["Content-Disposition"] = f"attachment; filename={nombre}"
    wb.save(r)
    return r


# ---------------------------------------------------------------- dentro de la app Android
PAQUETE_APP = "co.aquamana.recolectores"


def en_app(request):
    """¿La página se abrió dentro de la app Android? (la app agrega ?app=1; queda recordado en una cookie)."""
    return request.GET.get("app") == "1" or request.COOKIES.get("en_app") == "1"


def _marcar_app(request, respuesta):
    if request.GET.get("app") == "1":
        respuesta.set_cookie("en_app", "1", max_age=365 * 24 * 3600, samesite="Lax", secure=request.is_secure())
    return respuesta


def _a_la_app(accion, **datos):
    """Devuelve el control a la parte nativa de la app (misma ventana de ingreso, sesión guardada en el teléfono)."""
    from urllib.parse import urlencode
    consulta = urlencode(datos)
    url = (f"intent://{accion}{'?' + consulta if consulta else ''}#Intent;scheme=recolectores;package={PAQUETE_APP};"
           "end")
    r = HttpResponse(status=302)
    r["Location"] = url  # HttpResponseRedirect no admite el esquema intent://
    return r


def _token_app(usuario, request):
    import secrets as _s

    from .models import TokenMovil
    from .movil import _resumen
    token = _s.token_urlsafe(32)
    TokenMovil.objects.create(usuario=usuario, resumen=_resumen(token), dispositivo="Ingreso desde la web de la app",
                              equipo=(request.COOKIES.get("equipo") or "")[:64])
    return token


def entrar(request, firma):
    """Abre la parte web con la sesión iniciada, desde la app (dirección de un solo uso que vence en 2 minutos)."""
    from django.contrib.auth import get_user_model
    from django.core import signing
    from django.core.cache import caches
    try:
        valor = signing.TimestampSigner(salt="recoleccion-entrada").unsign(firma, max_age=120)
        pk, nonce = valor.split(":", 1)
    except (signing.BadSignature, ValueError):
        return redirect("recoleccion:ingresar")
    if not caches["compartido"].add(f"entrada:{nonce}", 1, 600):  # ya se usó
        return redirect("recoleccion:mapa" if request.user.is_authenticated else "recoleccion:ingresar")
    u = get_user_model().objects.filter(pk=pk, is_active=True).first()
    if not u or not hasattr(u, "recoleccion"):
        return redirect("recoleccion:ingresar")
    login(request, u, backend="django.contrib.auth.backends.ModelBackend")
    destino = request.GET.get("ir", "")
    r = redirect(destino if destino.startswith("/recoleccion/") else "recoleccion:mapa")
    r.set_cookie("en_app", "1", max_age=365 * 24 * 3600, samesite="Lax", secure=request.is_secure())
    return r


# ---------------------------------------------------------------- app pública
APK = settings.BASE_DIR / "static" / "recoleccion" / "app" / "recolectores-aquamana.apk"


def descargar_app(request):
    """Descarga del APK desde la web de recolección (archivo propio de esta app, no se maneja desde SIAA).
    Para publicar una versión nueva, reemplace static/recoleccion/app/recolectores-aquamana.apk y vuelva a publicar."""
    from django.http import FileResponse, Http404
    if not APK.exists():
        raise Http404("La app para Android aún no está disponible.")
    return FileResponse(open(APK, "rb"), as_attachment=True, filename="Recolectores-Aquamana.apk",
                        content_type="application/vnd.android.package-archive")


def _con_app(ctx):
    ctx["app_android"] = APK.exists()
    return ctx


def inicio(request):
    if request.user.is_authenticated:
        return redirect("recoleccion:mapa")
    return render(request, "recoleccion/inicio.html", _con_app({}))


def registro(request):
    form = RegistroForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            p = form.save()
            login(request, p.usuario, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, "Registro exitoso. ¡Bienvenido!")
            if en_app(request):  # la app guarda la sesión: no volverá a pedir la clave
                return _a_la_app("sesion", token=_token_app(p.usuario, request))
            return redirect("recoleccion:mapa")
        messages.error(request, "Por favor corrija los errores.")
    return _marcar_app(request, render(request, "recoleccion/registro.html", {"form": form}))


def ingresar(request):
    form = IngresoForm(request, request.POST or None)
    if request.method == "POST" and form.is_valid() and not solo_recoleccion(form.usuario):
        form.add_error(None, "Esta cuenta es de SIAA: la recolección se maneja desde SIAA.")
    elif request.method == "POST" and form.is_valid():
        login(request, form.usuario)
        if en_app(request):  # dentro de la app: la sesión queda en el teléfono (misma ventana de ingreso para todos)
            return _a_la_app("sesion", token=_token_app(form.usuario, request))
        p = perfil_de(form.usuario)
        if p and p.es_empleado:
            return redirect("recoleccion:empleado")
        siguiente = request.GET.get("next", "")
        return redirect(siguiente if siguiente.startswith("/recoleccion/") else "recoleccion:mapa")
    return _marcar_app(request, render(request, "recoleccion/ingresar.html", _con_app({"form": form})))


def salir(request):
    usuario = request.user if request.user.is_authenticated else None
    dentro = en_app(request)
    logout(request)
    if dentro:
        if usuario:  # cierra también la sesión guardada en el teléfono
            usuario.tokens_movil.filter(activo=True).update(activo=False)
        return _a_la_app("salir")
    return redirect("recoleccion:inicio")


@login_required(login_url=LOGIN)
def perfil(request):
    return render(request, "recoleccion/perfil.html", {"p": perfil_de(request.user)})


def manifest(request):
    icono = request.build_absolute_uri(static("recoleccion/logoaquamana.png"))
    m = {"name": "Recolectores Aquamaná", "short_name": "Aquamaná",
         "description": "Ubicación de vehículos de recolección en tiempo real",
         # mismas direcciones de la app anterior: así el celular reconoce la app ya instalada
         "id": "/vehiculos/mapa/", "start_url": request.build_absolute_uri("/vehiculos/mapa/"),
         "scope": request.build_absolute_uri("/"), "display": "fullscreen",
         "display_override": ["fullscreen", "standalone", "minimal-ui"], "background_color": "#ffffff",
         "theme_color": "#212529", "orientation": "portrait-primary",
         "icons": [{"src": icono, "sizes": s, "type": "image/png", "purpose": "any"} for s in ("192x192", "512x512")]}
    r = JsonResponse(m)
    r["Content-Type"] = "application/manifest+json; charset=utf-8"
    return r


SW = """
self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => e.respondWith(fetch(e.request)));
self.addEventListener('push', function(event) {
  if (!event.data) return;
  let data = {};
  try { data = event.data.json(); } catch (e) { data = { title: 'Alerta', body: event.data.text() }; }
  const icon = data.icon || '/static/recoleccion/logoaquamana.png';
  event.waitUntil(self.registration.showNotification(data.title || 'Notificación', {
    body: data.body || '', icon: icon, badge: icon, image: data.image || undefined,
    data: { url: data.url || '/recoleccion/mapa/' }, vibrate: data.vibrate || [200, 100, 200] }));
});
self.addEventListener('notificationclick', function(event) {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || '/recoleccion/mapa/';
  event.waitUntil(clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function(list) {
    for (const c of list) { if (c.url.includes(url)) return c.focus(); }
    return clients.openWindow(url);
  }));
});
""".strip()


def service_worker(request):
    r = HttpResponse(SW, content_type="application/javascript; charset=utf-8")
    r["Service-Worker-Allowed"] = "/"
    return r


@login_required(login_url=LOGIN)
def mapa(request):
    if not app_publica() and not es_admin(request.user):
        raise PermissionDenied
    p = perfil_de(request.user)  # conductores y empleados también ven todo lo de un usuario normal
    vehiculos = Vehiculo.objects.filter(activo=True).select_related("conductor")
    datos = [{"id": v.id, "placa": v.placa, "marca": v.marca, "modelo": v.modelo} for v in vehiculos]
    mi_vehiculo = vehiculos.filter(conductor=request.user).first() if p and p.es_conductor else None
    rutas_hoy = []
    if p and app_publica():
        from .models import RutaRecoleccion
        hoy = timezone.localdate()
        barrios = set(p.suscriptores.values_list("barrio_id", flat=True))
        for r in RutaRecoleccion.objects.filter(activa=True).prefetch_related("barrios"):
            nombres = {b.nombre.strip().lower() for b in r.barrios.all()}
            if r.pasa(hoy) and ({b.pk for b in r.barrios.all()} & barrios or (p.barrio or "").strip().lower() in nombres):
                rutas_hoy.append(r)
    return render(request, "recoleccion/mapa.html", {
        "base": _base(request), "admin": es_admin(request.user), "vehiculos": vehiculos,
        "vehiculos_json": json.dumps(datos), "vapid_public_key": push.claves()[0], "mi_vehiculo": mi_vehiculo,
        "conductores": {v.conductor for v in vehiculos}, "titulo": "Recolección: mapa en vivo",
        "app_android": app_publica() and APK.exists(), "rutas_hoy": rutas_hoy})


# ---------------------------------------------------------------- conductor
@login_required(login_url=LOGIN)
def conductor(request, vehiculo_id):
    v = get_object_or_404(Vehiculo, pk=vehiculo_id, activo=True)
    if not (request.user == v.conductor or es_admin(request.user)):
        raise PermissionDenied
    return render(request, "recoleccion/conductor.html", {"vehiculo": v, "base": _base(request),
                                                         "titulo": f"Vehículo {v.placa}"})


@login_required(login_url=LOGIN)
@require_POST
def actualizar_vehiculo(request, vehiculo_id):
    v = get_object_or_404(Vehiculo, pk=vehiculo_id, activo=True)
    if not (request.user == v.conductor or request.user.has_perm("recoleccion.add_ubicacionvehiculo")):
        return JsonResponse({"error": "No autorizado"}, status=403)
    c = _coordenadas(request)
    if not c:
        return JsonResponse({"error": "Faltan coordenadas"}, status=400)
    UbicacionVehiculo.objects.create(vehiculo=v, latitud=c[0], longitud=c[1])
    push.avisar_cercanos(v, *c)
    return JsonResponse({"status": "ok"})


# ---------------------------------------------------------------- empleado de campo
@login_required(login_url=LOGIN)
def empleado(request):
    p = perfil_de(request.user)
    if not p or not p.es_empleado:
        return redirect("recoleccion:mapa")
    return render(request, "recoleccion/empleado.html", {"p": p, "base": _base(request), "titulo": "Mi ubicación"})


@login_required(login_url=LOGIN)
@require_POST
def actualizar_empleado(request):
    p = perfil_de(request.user)
    if not p or not p.es_empleado or not p.rastrear:
        return JsonResponse({"error": "No autorizado"}, status=403)
    c = _coordenadas(request)
    if not c:
        return JsonResponse({"error": "Faltan coordenadas"}, status=400)
    UbicacionEmpleado.objects.create(perfil=p, latitud=c[0], longitud=c[1])
    return JsonResponse({"status": "ok"})


@login_required(login_url=LOGIN)
def api_mi_historial(request):
    p = perfil_de(request.user)
    if not p:
        return JsonResponse({"error": "Sin perfil"}, status=401)
    try:
        limite = min(int(request.GET.get("limit", 2000)), 5000)
    except ValueError:
        limite = 2000
    rows = list(p.ubicaciones.order_by("-timestamp", "-pk")[:limite])
    return JsonResponse([_punto(u) for u in reversed(rows)], safe=False)


# ---------------------------------------------------------------- API del mapa (vehículos)
@login_required(login_url=LOGIN)
def api_historial(request, vehiculo_id):
    """Ciudadanos: solo la última posición. Administrador: las últimas 2000 (para trazar la línea roja)."""
    get_object_or_404(Vehiculo, pk=vehiculo_id, activo=True)
    qs = UbicacionVehiculo.objects.filter(vehiculo_id=vehiculo_id).order_by("-timestamp", "-pk")
    return JsonResponse([_punto(u) for u in qs[:2000 if es_admin(request.user) else 1]], safe=False)


@login_required(login_url=LOGIN)
def api_historial_filtro(request):
    _solo_admin(request)
    qs = UbicacionVehiculo.objects.select_related("vehiculo__conductor")
    if request.GET.get("vehiculo"):
        qs = qs.filter(vehiculo_id=request.GET["vehiculo"])
    if request.GET.get("conductor"):
        qs = qs.filter(vehiculo__conductor_id=request.GET["conductor"])
    mes = request.GET.get("mes")  # AAAA-MM
    if mes and len(mes) == 7:
        qs = qs.filter(timestamp__year=int(mes[:4]), timestamp__month=int(mes[5:]))
    qs = _rango(qs, request.GET.get("desde") or request.GET.get("fecha_inicio"),
                request.GET.get("hasta") or request.GET.get("fecha_fin"))
    datos = []
    for u in qs.order_by("timestamp", "pk")[:20000]:
        d = _punto(u)
        d.update(vehiculo_id=u.vehiculo_id, vehiculo__placa=u.vehiculo.placa,
                 conductor_nombre=u.vehiculo.conductor.get_full_name())
        datos.append(d)
    return JsonResponse(datos, safe=False)


@login_required(login_url=LOGIN)
def api_recorrido(request, vehiculo_id, fecha):
    _solo_admin(request)
    return _dia(UbicacionVehiculo.objects.filter(vehiculo_id=vehiculo_id), fecha)


@login_required(login_url=LOGIN)
def api_recorrido_rango(request):
    _solo_admin(request)
    try:
        vid = int(request.GET.get("vehiculo"))
    except (TypeError, ValueError):
        return JsonResponse({"error": "vehiculo requerido"}, status=400)
    g = request.GET
    qs = _rango(UbicacionVehiculo.objects.filter(vehiculo_id=vid), g.get("desde"), g.get("hasta"), g.get("exacto"))
    return _recorrido(list(qs.order_by("timestamp", "pk")), g.get("exacto"))


@login_required(login_url=LOGIN)
@require_POST
def api_ubicacion_ciudadano(request):
    c = _coordenadas(request)
    if not c:
        return JsonResponse({"error": "Faltan coordenadas"}, status=400)
    UbicacionCiudadano.objects.update_or_create(usuario=request.user, defaults={"latitud": c[0], "longitud": c[1]})
    return JsonResponse({"status": "ok"})


@login_required(login_url=LOGIN)
@require_POST
def api_push_suscribir(request):
    if not push.habilitado():
        return JsonResponse({"error": "Push no configurado en el servidor"}, status=503)
    d = _json(request)
    keys = d.get("keys") or {}
    if not d.get("endpoint") or not keys.get("p256dh") or not keys.get("auth"):
        return JsonResponse({"error": "Suscripción inválida"}, status=400)
    SuscripcionPush.objects.update_or_create(endpoint=d["endpoint"][:600], defaults={
        "usuario": request.user, "p256dh": keys["p256dh"], "auth": keys["auth"], "activo": True,
        "user_agent": request.META.get("HTTP_USER_AGENT", "")[:255]})
    return JsonResponse({"status": "ok"})


@login_required(login_url=LOGIN)
@require_POST
def api_push_cancelar(request):
    endpoint = (_json(request).get("endpoint") or "").strip()
    qs = SuscripcionPush.objects.filter(usuario=request.user)
    (qs.filter(endpoint=endpoint) if endpoint else qs).update(activo=False)
    return JsonResponse({"status": "ok"})


@login_required(login_url=LOGIN)
def api_novedades(request):
    datos = []
    for n in Novedad.objects.filter(activo=True)[:10]:
        img = n.imagen_url or (request.build_absolute_uri(n.imagen.url) if n.imagen else "")
        datos.append({"id": n.id, "titulo": n.titulo, "mensaje": n.mensaje, "imagen": img,
                      "fecha_creacion": n.fecha_creacion.isoformat()})
    return JsonResponse(datos, safe=False)


@login_required(login_url=LOGIN)
def api_comentarios(request):
    if request.method == "POST":
        d = _json(request)
        mensaje = (d.get("mensaje") or "").strip()
        if not mensaje:
            return JsonResponse({"error": "Escriba el comentario."}, status=400)
        try:
            cal = int(d["calificacion"]) if d.get("calificacion") else None
        except (TypeError, ValueError):
            cal = None
        if cal is not None and not 1 <= cal <= 5:
            cal = None
        c = Comentario.objects.create(usuario=request.user, mensaje=mensaje[:2000], calificacion=cal)
        return JsonResponse({"status": "ok", "id": c.id})
    _solo_admin(request, "recoleccion.view_comentario")
    datos = [{"usuario__first_name": c.usuario.first_name, "usuario__last_name": c.usuario.last_name,
              "mensaje": c.mensaje, "calificacion": c.calificacion, "fecha_creacion": c.fecha_creacion.isoformat()}
             for c in Comentario.objects.select_related("usuario")[:50]]
    return JsonResponse(datos, safe=False)


@login_required(login_url=LOGIN)
def api_exportar_excel(request):
    _solo_admin(request)
    g = request.GET
    ids = [x for x in g.get("ids", "").split(",") if x.strip().isdigit()]
    if g.get("vehiculo", "").isdigit():
        qs = _rango(UbicacionVehiculo.objects.filter(vehiculo_id=int(g["vehiculo"])), g.get("desde"), g.get("hasta"))
        v = Vehiculo.objects.filter(pk=int(g["vehiculo"])).first()
        nombre = f"veh_{v.placa.replace(' ', '')}_export.xlsx" if v else "vehiculo_ubicaciones_rango.xlsx"
    elif ids:
        qs, nombre = UbicacionVehiculo.objects.filter(pk__in=ids), "ubicaciones_exportadas.xlsx"
    else:
        return HttpResponse("Indique ids o un vehículo", status=400)
    filas = []
    for u in qs.select_related("vehiculo__conductor").order_by("timestamp", "pk"):
        t = timezone.localtime(u.timestamp)
        filas.append([u.vehiculo.placa, u.vehiculo.conductor.get_full_name(), t.strftime("%Y-%m-%d"),
                      t.strftime("%H:%M:%S"), u.latitud, u.longitud])
    return _excel(nombre, ["Vehículo", "Conductor", "Fecha", "Hora", "Latitud", "Longitud"], filas)


@login_required(login_url=LOGIN)
@require_POST
def api_eliminar_ubicaciones(request):
    _solo_admin(request, "recoleccion.delete_ubicacionvehiculo")
    ids = [int(i) for i in _json(request).get("ids", []) if str(i).isdigit()]
    if not ids:
        return JsonResponse({"error": "No se pudieron eliminar"}, status=400)
    n, _ = UbicacionVehiculo.objects.filter(pk__in=ids).delete()
    return JsonResponse({"status": "ok", "deleted": n})


# ---------------------------------------------------------------- administración (pantallas dentro de SIAA)
@login_required
def historial(request):
    _solo_admin(request)
    vehiculos = Vehiculo.objects.select_related("conductor")
    return render(request, "recoleccion/historial.html", {"vehiculos": vehiculos,
                                                          "conductores": {v.conductor for v in vehiculos},
                                                          "titulo": "Historial de ubicaciones"})


@login_required
def mapa_empleados(request):
    _solo_admin(request, "recoleccion.view_ubicacionempleado")
    emps = PerfilRecoleccion.objects.filter(tipo="EMPLEADO", usuario__is_active=True).select_related("usuario")
    datos = [{"id": e.id, "nombre": e.nombre, "cargo": e.get_cargo_display() or "Empleado"} for e in emps]
    return render(request, "recoleccion/mapa_empleados.html", {"empleados_json": json.dumps(datos),
                                                               "titulo": "Ubicación de empleados"})


@login_required
def api_emp_historial(request, perfil_id):
    _solo_admin(request, "recoleccion.view_ubicacionempleado")
    return JsonResponse([_punto(u) for u in UbicacionEmpleado.objects.filter(perfil_id=perfil_id)
                         .order_by("-timestamp", "-pk")[:2000]], safe=False)


@login_required
def api_emp_filtro(request):
    _solo_admin(request, "recoleccion.view_ubicacionempleado")
    g = request.GET
    if not str(g.get("empleado", "")).isdigit():
        return JsonResponse([], safe=False)
    p = get_object_or_404(PerfilRecoleccion, pk=int(g["empleado"]))
    qs = _rango(p.ubicaciones.all(), g.get("desde") or g.get("fecha_inicio"), g.get("hasta") or g.get("fecha_fin"))
    datos = []
    for u in qs.order_by("-timestamp", "-pk")[:20000]:
        d = _punto(u)
        d.update(empleado_id=p.pk, empleado_nombre=p.nombre)
        datos.append(d)
    return JsonResponse(datos, safe=False)


@login_required
def api_emp_recorrido(request, perfil_id, fecha):
    _solo_admin(request, "recoleccion.view_ubicacionempleado")
    return _dia(UbicacionEmpleado.objects.filter(perfil_id=perfil_id), fecha)


@login_required
def api_emp_recorrido_rango(request):
    _solo_admin(request, "recoleccion.view_ubicacionempleado")
    g = request.GET
    try:
        pid = int(g.get("empleado"))
    except (TypeError, ValueError):
        return JsonResponse({"error": "empleado requerido"}, status=400)
    qs = _rango(UbicacionEmpleado.objects.filter(perfil_id=pid), g.get("desde"), g.get("hasta"), g.get("exacto"))
    return _recorrido(list(qs.order_by("timestamp", "pk")), g.get("exacto"))


@login_required
def api_emp_exportar(request):
    _solo_admin(request, "recoleccion.view_ubicacionempleado")
    g = request.GET
    p = get_object_or_404(PerfilRecoleccion, pk=g.get("empleado") or 0)
    filas = []
    for u in _rango(p.ubicaciones.all(), g.get("desde"), g.get("hasta")).order_by("timestamp", "pk"):
        t = timezone.localtime(u.timestamp)
        filas.append([p.nombre, p.get_cargo_display(), t.strftime("%Y-%m-%d"), t.strftime("%H:%M:%S"),
                      u.latitud, u.longitud])
    return _excel(f"empleado_{p.documento}_ubicaciones.xlsx",
                  ["Empleado", "Cargo", "Fecha", "Hora", "Latitud", "Longitud"], filas)
