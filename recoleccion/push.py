"""Notificaciones push (Web Push, RFC 8291 + VAPID RFC 8292) sin librerías extra: solo `cryptography`.

Claves en el .env (o en las variables de Railway):
    VAPID_PUBLIC_KEY   clave pública en base64url (la que usa el navegador)
    VAPID_PRIVATE_KEY  clave privada: base64url de 32 bytes, DER en base64url o PEM
    VAPID_CLAIMS_SUB   mailto:correo@empresa.com
Genere un par nuevo con `python manage.py generar_claves_push`.
"""
import base64
import json
import logging
import math
import os
import queue
import struct
import threading
import time
from datetime import timedelta
from urllib.parse import urlparse

import requests
from cryptography.hazmat.primitives import hashes, hmac, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.cache import caches
from django.db import close_old_connections
from django.utils import timezone

log = logging.getLogger("siaa.recoleccion")
ALERTA_DISTANCIAS_M = [120, 80, 40, 20]
ICONO = "/static/recoleccion/logoaquamana.png"


def _b64d(s):
    s = s.strip()
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _b64e(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def claves():
    pub = (getattr(settings, "VAPID_PUBLIC_KEY", "") or "").strip()
    priv = (getattr(settings, "VAPID_PRIVATE_KEY", "") or "").strip()
    return pub, priv


def habilitado():
    pub, priv = claves()
    return bool(pub and priv)


def _clave_privada(texto):
    if "BEGIN" in texto:
        return serialization.load_pem_private_key(texto.replace("\\n", "\n").encode(), password=None)
    datos = _b64d(texto)
    if len(datos) == 32:
        return ec.derive_private_key(int.from_bytes(datos, "big"), ec.SECP256R1())
    return serialization.load_der_private_key(datos, password=None)


def _hkdf(salt, ikm, info, largo):
    h = hmac.HMAC(salt, hashes.SHA256())
    h.update(ikm)
    prk = h.finalize()
    h = hmac.HMAC(prk, hashes.SHA256())
    h.update(info + b"\x01")
    return h.finalize()[:largo]


def cifrar(payload, p256dh, auth):
    """Cuerpo cifrado aes128gcm para la suscripción del navegador."""
    ua_pub_bytes = _b64d(p256dh)
    auth_secret = _b64d(auth)
    ua_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub_bytes)
    as_priv = ec.generate_private_key(ec.SECP256R1())
    as_pub_bytes = as_priv.public_key().public_bytes(serialization.Encoding.X962,
                                                     serialization.PublicFormat.UncompressedPoint)
    secreto = as_priv.exchange(ec.ECDH(), ua_pub)
    ikm = _hkdf(auth_secret, secreto, b"WebPush: info\x00" + ua_pub_bytes + as_pub_bytes, 32)
    salt = os.urandom(16)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    cifrado = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    return salt + struct.pack("!IB", 4096, len(as_pub_bytes)) + as_pub_bytes + cifrado


def _jwt_vapid(endpoint, priv):
    u = urlparse(endpoint)
    sub = (getattr(settings, "VAPID_CLAIMS_SUB", "") or "").strip() or "mailto:admin@example.com"
    if "@" in sub and not sub.startswith("mailto:"):
        sub = f"mailto:{sub}"
    cabecera = _b64e(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    cuerpo = _b64e(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": sub},
                              separators=(",", ":")).encode())
    firmado = f"{cabecera}.{cuerpo}".encode()
    r, s = decode_dss_signature(_clave_privada(priv).sign(firmado, ec.ECDSA(hashes.SHA256())))
    return f"{cabecera}.{cuerpo}.{_b64e(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def enviar(sub, datos):
    """Envía un aviso a una suscripción. Devuelve False si la suscripción ya no sirve (se desactiva)."""
    pub, priv = claves()
    cuerpo = cifrar(json.dumps(datos).encode(), sub.p256dh, sub.auth)
    r = requests.post(sub.endpoint, data=cuerpo, timeout=10, headers={
        "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": "86400",
        "Urgency": "high", "Authorization": f"vapid t={_jwt_vapid(sub.endpoint, priv)}, k={pub}"})
    if r.status_code in (404, 410):  # el navegador canceló la suscripción
        sub.activo = False
        sub.save(update_fields=["activo", "actualizado"])
        return False
    if r.status_code >= 400:
        log.warning("Push rechazado %s: %s", r.status_code, r.text[:200])
    return r.status_code < 400


def _a_todas(subs, datos):
    for s in subs:
        try:
            enviar(s, datos)
        except Exception as e:  # nunca romper el flujo por un aviso
            log.warning("No se pudo enviar el aviso: %s", e)


_cola = queue.Queue()
_hilo = None
_candado = threading.Lock()


def _trabajador():
    while True:
        funcion, args = _cola.get()
        try:
            funcion(*args)
        except Exception as e:  # noqa: BLE001
            log.warning("Aviso en segundo plano falló: %s", e)
        finally:
            close_old_connections()
            _cola.task_done()


def _en_segundo_plano(funcion, *args):
    """Una sola cola de envíos: la facturación masiva no abre miles de hilos ni demora la respuesta."""
    global _hilo
    if getattr(settings, "TESTING", False):
        return funcion(*args)
    with _candado:
        if _hilo is None or not _hilo.is_alive():
            _hilo = threading.Thread(target=_trabajador, daemon=True, name="avisos-push")
            _hilo.start()
    _cola.put((funcion, args))


def url_absoluta(ruta):
    base = (getattr(settings, "SITE_URL", "") or "").rstrip("/")
    return f"{base}{ruta}" if base and ruta.startswith("/") else ruta


def avisar_usuarios(usuario_ids, tipo, titulo, mensaje, url):
    """Guarda el aviso en la bandeja de la app de cada usuario y lo envía a sus celulares."""
    from .models import Notificacion, SuscripcionPush
    ids = list(set(usuario_ids))
    if not ids:
        return
    Notificacion.objects.bulk_create([Notificacion(usuario_id=u, tipo=tipo, titulo=titulo[:200], mensaje=mensaje[:500],
                                                   url=url) for u in ids])
    if habilitado():
        datos = {"title": titulo, "body": mensaje[:180], "url": url, "icon": ICONO, "vibrate": [200, 100, 200]}
        _en_segundo_plano(lambda: _a_todas(list(SuscripcionPush.objects.filter(usuario_id__in=ids, activo=True)), datos))


def avisar_novedad(novedad):
    if not habilitado():
        return
    from .models import SuscripcionPush
    imagen = novedad.imagen_url or (url_absoluta(novedad.imagen.url) if novedad.imagen else "")
    datos = {"title": f"Novedad: {novedad.titulo}", "body": novedad.mensaje[:180], "url": "/recoleccion/mapa/",
             "icon": ICONO, "image": imagen, "vibrate": [300, 120, 300, 120, 300]}
    _en_segundo_plano(lambda: _a_todas(list(SuscripcionPush.objects.filter(activo=True)), datos))


def distancia_m(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371000.0 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _cercanos(vehiculo_id, placa, lat, lng):
    from .models import SuscripcionPush, UbicacionCiudadano
    cache = caches["compartido"]  # la comparten todos los procesos: el mismo aviso no sale dos veces
    recientes = timezone.now() - timedelta(minutes=20)
    for u in UbicacionCiudadano.objects.filter(timestamp__gte=recientes, usuario__is_active=True,
                                               usuario__recoleccion__tipo="CIUDADANO"):
        dist = distancia_m(float(lat), float(lng), u.latitud, u.longitud)
        clave = f"push-band-next:{u.usuario_id}:{vehiculo_id}"
        banda = cache.get(clave, ALERTA_DISTANCIAS_M[0])
        if dist > ALERTA_DISTANCIAS_M[0] + 30:  # el camión se alejó: reinicia los avisos
            cache.set(clave, ALERTA_DISTANCIAS_M[0], timeout=3600)
            continue
        if banda is None or dist > banda:
            continue
        i = ALERTA_DISTANCIAS_M.index(banda)
        cache.set(clave, ALERTA_DISTANCIAS_M[i + 1] if i + 1 < len(ALERTA_DISTANCIAS_M) else None, timeout=3600)
        _a_todas(SuscripcionPush.objects.filter(usuario_id=u.usuario_id, activo=True), {
            "title": "Camión cerca",
            "body": f"El camión {placa.upper()} está a menos de {banda} metros. Por favor saque la basura.",
            "url": "/recoleccion/mapa/", "icon": ICONO, "vibrate": [250, 120, 250, 120, 250]})


def avisar_cercanos(vehiculo, lat, lng):
    """Avisos escalonados (120, 80, 40 y 20 m) a los ciudadanos cerca del camión."""
    if habilitado():
        _en_segundo_plano(_cercanos, vehiculo.pk, vehiculo.placa, lat, lng)


def generar_claves():
    priv = ec.generate_private_key(ec.SECP256R1())
    pub = priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return _b64e(pub), _b64e(priv.private_numbers().private_value.to_bytes(32, "big"))
