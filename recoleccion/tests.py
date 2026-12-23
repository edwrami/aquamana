import json
import sqlite3
import tempfile
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from . import push
from .models import (Comentario, Novedad, PerfilRecoleccion, SuscripcionPush, UbicacionCiudadano, UbicacionEmpleado,
                     UbicacionVehiculo, Vehiculo)

PUB, PRIV = push.generar_claves()
VAPID = dict(VAPID_PUBLIC_KEY=PUB, VAPID_PRIVATE_KEY=PRIV, VAPID_CLAIMS_SUB="mailto:prueba@siaa.co")


def perfil(doc, tipo="CIUDADANO", clave="Clave-segura-123", **k):
    u = User.objects.create_user(doc, password=clave, first_name="Nombre", last_name=doc)
    return PerfilRecoleccion.objects.create(usuario=u, documento=doc, tipo=tipo, **k)


APP = dict(ROOT_URLCONF="recoleccion.urls_app", SIAA_SOLO_RECOLECCION=True, LOGIN_URL="/recoleccion/ingresar/")


class Base(TestCase):
    def setUp(self):
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        self.admin = User.objects.create_superuser("adm", "", "x")
        self.encargado = User.objects.create_user("encargado", password="x")  # designado por el administrador
        self.encargado.groups.add(Group.objects.get(name="Recolección (camiones y ciudadanos)"))
        self.ciudadano = perfil("1001")
        self.conductor = perfil("2002", "CONDUCTOR")
        self.empleado = perfil("3003", "EMPLEADO", cargo="OPERADOR")
        self.v = Vehiculo.objects.create(placa="ABC123", marca="Chevrolet", modelo="NPR", conductor=self.conductor.usuario)

    def post_json(self, c, url, datos):
        return c.post(url, json.dumps(datos), content_type="application/json")

    def cliente(self, usuario):
        c = Client()
        c.force_login(usuario)
        return c


@override_settings(**APP)
class AppPublicaTests(Base):
    """El servicio con la dirección pública del Recolector."""

    def test_direcciones_de_la_app_anterior(self):
        c = Client()
        self.assertRedirects(c.get("/"), "/recoleccion/", fetch_redirect_response=False)
        self.assertRedirects(c.get("/vehiculos/mapa/"), "/recoleccion/mapa/", fetch_redirect_response=False)
        self.assertRedirects(c.get("/usuarios/login/"), "/recoleccion/ingresar/", fetch_redirect_response=False)
        self.assertEqual(c.get("/sw.js")["Service-Worker-Allowed"], "/")
        m = c.get("/manifest.webmanifest").json()
        self.assertEqual(m["id"], "/vehiculos/mapa/")

    def test_ninguna_pantalla_de_siaa(self):
        c = self.cliente(self.ciudadano.usuario)
        for url in ("/ingresar/", "/nomina/empleado/", "/talento/", "/admin/", "/configuracion/", "/recoleccion/historial/",
                    "/recoleccion/vehiculo/nuevo/", "/recoleccion/api/historial/filtro/", "/archivos/talento/1/x.pdf"):
            with self.subTest(url=url):
                self.assertEqual(c.get(url).status_code, 404)

    def test_cuentas_de_siaa_no_entran_a_la_app(self):
        r = Client().post(reverse("recoleccion:ingresar"), {"documento": "encargado", "password": "x"})
        self.assertContains(r, "se maneja desde SIAA")
        c = self.cliente(self.admin)
        self.assertEqual(c.get(reverse("recoleccion:mapa")).status_code, 403)
        self.assertNotIn("_auth_user_id", c.session)  # se cerró la sesión

    def test_registro_avisa_si_ya_es_conductor_o_empleado(self):
        r = Client().post(reverse("recoleccion:registro"), {
            "documento": "2002", "first_name": "X", "last_name": "Y", "direccion": "d", "barrio": "b",
            "municipio": "m", "telefono": "1", "password1": "Recolector-2026", "password2": "Recolector-2026"})
        self.assertContains(r, "ya está registrado como conductor")

    def test_dentro_de_la_app_la_sesion_queda_en_el_telefono(self):
        c = Client()
        c.get(reverse("recoleccion:registro") + "?app=1")
        r = c.post(reverse("recoleccion:registro"), {
            "documento": "6006", "first_name": "Eva", "last_name": "Sol", "direccion": "Cra 2", "barrio": "Norte",
            "municipio": "Villamaría", "telefono": "301", "password1": "Recolector-2026", "password2": "Recolector-2026"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].startswith("intent://sesion?token="))
        self.assertIn("package=co.aquamana.recolectores", r["Location"])
        token = r["Location"].split("token=")[1].split("#")[0]
        self.assertEqual(Client().get(reverse("recoleccion:movil_estado"),
                                      HTTP_AUTHORIZATION=f"Bearer {token}").json()["tipo"], "CIUDADANO")
        r = c.get(reverse("recoleccion:salir"))
        self.assertTrue(r["Location"].startswith("intent://salir"))
        self.assertEqual(Client().get(reverse("recoleccion:movil_estado"),
                                      HTTP_AUTHORIZATION=f"Bearer {token}").status_code, 401)

    def test_conductor_y_empleado_tienen_lo_de_un_usuario_normal(self):
        for p in (self.conductor, self.empleado):
            c = self.cliente(p.usuario)
            for url in ("recoleccion:mapa", "recoleccion:mi_cuenta", "recoleccion:pqrs", "recoleccion:horarios",
                        "recoleccion:publicaciones", "recoleccion:bandeja"):
                with self.subTest(tipo=p.tipo, url=url):
                    self.assertEqual(c.get(reverse(url)).status_code, 200)

    def test_registro_e_ingreso_por_documento(self):
        c = Client()
        r = c.post(reverse("recoleccion:registro"), {
            "documento": "5005", "first_name": "Ana", "last_name": "Ruiz", "direccion": "Cra 1", "barrio": "Centro",
            "municipio": "Villamaría", "telefono": "300", "password1": "Recolector-2026", "password2": "Recolector-2026"})
        self.assertRedirects(r, reverse("recoleccion:mapa"))
        self.assertEqual(PerfilRecoleccion.objects.get(documento="5005").tipo, "CIUDADANO")
        c.logout()
        r = c.post(reverse("recoleccion:ingresar"), {"documento": "5005", "password": "Recolector-2026"})
        self.assertRedirects(r, reverse("recoleccion:mapa"))
        r = c.post(reverse("recoleccion:ingresar"), {"documento": "5005", "password": "mala"})
        self.assertContains(r, "incorrectos")

    def test_mapa_del_ciudadano(self):
        r = self.cliente(self.ciudadano.usuario).get(reverse("recoleccion:mapa"))
        self.assertContains(r, "Recolectores Aquamaná")
        self.assertContains(r, "chkNotificaciones")
        self.assertContains(r, "register('/sw.js'")
        self.assertNotContains(r, "filtroVehiculo")
        self.assertNotContains(r, "Nómina")

    def test_conductor_transmite_y_ciudadano_ve_solo_la_ultima(self):
        c = self.cliente(self.conductor.usuario)
        self.assertEqual(c.get(reverse("recoleccion:conductor", args=[self.v.pk])).status_code, 200)
        url = reverse("recoleccion:actualizar_vehiculo", args=[self.v.pk])
        for i in range(3):
            self.assertEqual(self.post_json(c, url, {"latitud": 5.0 + i / 1000, "longitud": -75.5}).status_code, 200)
        self.assertEqual(self.post_json(c, url, {"latitud": "x"}).status_code, 400)
        otro = self.cliente(self.ciudadano.usuario)
        self.assertEqual(self.post_json(otro, url, {"latitud": 5, "longitud": -75}).status_code, 403)
        datos = otro.get(reverse("recoleccion:api_historial", args=[self.v.pk])).json()
        self.assertEqual(len(datos), 1)
        self.assertAlmostEqual(datos[0]["latitud"], 5.002)

    def test_csrf_obligatorio(self):
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.conductor.usuario)
        r = self.post_json(c, reverse("recoleccion:actualizar_vehiculo", args=[self.v.pk]),
                           {"latitud": 5, "longitud": -75})
        self.assertEqual(r.status_code, 403)

    def test_comentario_del_ciudadano(self):
        c = self.cliente(self.ciudadano.usuario)
        url = reverse("recoleccion:api_comentarios")
        self.assertEqual(self.post_json(c, url, {"mensaje": "Muy puntual", "calificacion": "5"}).status_code, 200)
        self.assertEqual(self.post_json(c, url, {"mensaje": "  "}).status_code, 400)
        self.assertEqual(c.get(url).status_code, 403)  # la lista solo la ve SIAA

    def test_empleado_de_campo(self):
        c = Client()
        r = c.post(reverse("recoleccion:ingresar"), {"documento": "3003", "password": "Clave-segura-123"})
        self.assertRedirects(r, reverse("recoleccion:empleado"))
        self.assertEqual(self.post_json(c, reverse("recoleccion:actualizar_empleado"),
                                        {"latitud": 5.1, "longitud": -75.4}).status_code, 200)
        self.assertEqual(len(c.get(reverse("recoleccion:api_mi_historial")).json()), 1)
        self.empleado.rastrear = False
        self.empleado.save()
        self.assertEqual(self.post_json(c, reverse("recoleccion:actualizar_empleado"),
                                        {"latitud": 5.1, "longitud": -75.4}).status_code, 403)
        self.assertEqual(UbicacionEmpleado.objects.count(), 1)


class GestionEnSiaaTests(Base):
    """SIAA: el administrador o el encargado designado manejan la información; los externos no entran."""

    def test_cuentas_externas_no_entran_a_siaa(self):
        for p in (self.ciudadano, self.conductor, self.empleado):
            r = Client().post("/ingresar/", {"username": p.documento, "password": "Clave-segura-123"}, follow=True)
            with self.subTest(doc=p.documento):
                self.assertEqual(r.status_code, 403)
                self.assertContains(r, "Esta cuenta es de la app de recolección", status_code=403)
        c = self.cliente(self.ciudadano.usuario)
        self.assertEqual(c.get("/").status_code, 403)
        self.assertNotIn("_auth_user_id", c.session)
        for url in ("/recoleccion/", "/recoleccion/registro/", "/recoleccion/ingresar/", "/sw.js"):
            with self.subTest(url=url):
                self.assertEqual(Client().get(url).status_code, 404)

    def test_encargado_designado_maneja_todo(self):
        for i in range(3):
            UbicacionVehiculo.objects.create(vehiculo=self.v, latitud=5 + i, longitud=-75)
        c = self.cliente(self.encargado)
        r = c.get(reverse("recoleccion:mapa"))
        self.assertContains(r, "filtroVehiculo")
        self.assertContains(r, "Mapa en vivo de camiones")  # menú de SIAA
        self.assertEqual(len(c.get(reverse("recoleccion:api_historial", args=[self.v.pk])).json()), 3)
        datos = c.get(reverse("recoleccion:api_historial_filtro") + f"?vehiculo={self.v.pk}").json()
        self.assertEqual(len(datos), 3)
        self.assertEqual(datos[0]["vehiculo__placa"], "ABC123")
        r = c.get(reverse("recoleccion:api_exportar_excel") + f"?vehiculo={self.v.pk}")
        self.assertIn("spreadsheetml", r["Content-Type"])
        hoy = datos[0]["timestamp"][:10]
        self.assertEqual(c.get(reverse("recoleccion:api_recorrido", args=[self.v.pk, hoy])).json()["total_puntos"], 3)
        rango = c.get(reverse("recoleccion:api_recorrido_rango") + f"?vehiculo={self.v.pk}&desde={hoy}&hasta={hoy}"
                      f"&exacto={datos[1]['timestamp'][:19]}").json()
        self.assertEqual(rango["total_puntos"], 3)
        self.assertIsNotNone(rango["punto_cercano_exacto"])
        r = self.post_json(c, reverse("recoleccion:api_eliminar_ubicaciones"), {"ids": [datos[0]["id"]]})
        self.assertEqual(r.json()["deleted"], 1)
        Comentario.objects.create(usuario=self.ciudadano.usuario, mensaje="Bien", calificacion=4)
        self.assertEqual(c.get(reverse("recoleccion:api_comentarios")).json()[0]["calificacion"], 4)
        for url in [reverse("recoleccion:historial"), reverse("recoleccion:mapa_empleados")] + [
                reverse(f"recoleccion:{n}_lista") for n in ("vehiculo", "perfilrecoleccion", "novedad", "comentario")] + [
                reverse(f"recoleccion:{n}_crear") for n in ("vehiculo", "perfilrecoleccion", "novedad")]:
            with self.subTest(url=url):
                self.assertEqual(c.get(url).status_code, 200)

    def test_sin_el_rol_no_se_ve_la_recoleccion(self):
        sin = User.objects.create_user("contador2", password="x")
        sin.groups.add(Group.objects.get(name="Contabilidad"))
        c = self.cliente(sin)
        self.assertEqual(c.get(reverse("recoleccion:mapa")).status_code, 403)
        self.assertEqual(c.get(reverse("recoleccion:historial")).status_code, 403)
        self.assertEqual(c.get(reverse("recoleccion:vehiculo_lista")).status_code, 403)

    def test_seguimiento_de_empleados(self):
        UbicacionEmpleado.objects.create(perfil=self.empleado, latitud=5.1, longitud=-75.4)
        c = self.cliente(self.encargado)
        self.assertEqual(len(c.get(reverse("recoleccion:api_emp_historial", args=[self.empleado.pk])).json()), 1)
        self.assertEqual(len(c.get(reverse("recoleccion:api_emp_filtro") + f"?empleado={self.empleado.pk}").json()), 1)
        self.assertIn("spreadsheetml", c.get(reverse("recoleccion:api_emp_exportar") +
                                             f"?empleado={self.empleado.pk}")["Content-Type"])

    def test_crea_conductor_con_clave_y_vehiculo(self):
        c = self.cliente(self.encargado)
        r = c.post(reverse("recoleccion:perfilrecoleccion_crear"), {
            "tipo": "CONDUCTOR", "documento": "7007", "first_name": "Luis", "last_name": "Mora",
            "password": "Conductor-2026", "activo": "on", "rastrear": "on"})
        self.assertEqual(r.status_code, 302, r.content[:2000])
        self.assertTrue(Client().login(username="7007", password="Conductor-2026"))
        r = c.post(reverse("recoleccion:vehiculo_crear"), {"placa": "xyz987", "marca": "Kenworth", "modelo": "T800",
                                                           "capacidad": "10", "conductor": User.objects.get(username="7007").pk,
                                                           "activo": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Vehiculo.objects.filter(placa="XYZ987").exists())


def descifrar(cuerpo, ua_priv, auth):
    """Lado del navegador (RFC 8291), para comprobar el cifrado."""
    salt, rs, idlen = cuerpo[:16], cuerpo[16:20], cuerpo[20]
    as_pub = cuerpo[21:21 + idlen]
    datos = cuerpo[21 + idlen:]
    ua_pub = ua_priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    secreto = ua_priv.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub))
    ikm = push._hkdf(auth, secreto, b"WebPush: info\x00" + ua_pub + as_pub, 32)
    cek = push._hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = push._hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    plano = AESGCM(cek).decrypt(nonce, datos, None)
    assert plano.endswith(b"\x02")
    return plano[:-1]


@override_settings(**VAPID)
class PushTests(TestCase):
    def setUp(self):
        self.ua_priv = ec.generate_private_key(ec.SECP256R1())
        self.auth = b"0123456789abcdef"
        ua_pub = self.ua_priv.public_key().public_bytes(serialization.Encoding.X962,
                                                        serialization.PublicFormat.UncompressedPoint)
        self.ciudadano = perfil("1001")
        self.sub = SuscripcionPush.objects.create(usuario=self.ciudadano.usuario,
                                                  endpoint="https://fcm.googleapis.com/fcm/send/abc",
                                                  p256dh=push._b64e(ua_pub), auth=push._b64e(self.auth))
        conductor = perfil("2002", "CONDUCTOR")
        self.v = Vehiculo.objects.create(placa="ABC123", marca="X", modelo="Y", conductor=conductor.usuario)

    def enviados(self, post):
        return [json.loads(descifrar(c.kwargs["data"], self.ua_priv, self.auth)) for c in post.call_args_list]

    def test_cifrado_y_firma_vapid(self):
        with mock.patch("recoleccion.push.requests.post", return_value=mock.Mock(status_code=201)) as post:
            self.assertTrue(push.enviar(self.sub, {"title": "Hola"}))
        self.assertEqual(self.enviados(post), [{"title": "Hola"}])
        h = post.call_args.kwargs["headers"]
        self.assertEqual(h["Content-Encoding"], "aes128gcm")
        token = h["Authorization"].split("t=")[1].split(",")[0]
        cab, cuerpo, firma = token.split(".")
        claims = json.loads(push._b64d(cuerpo))
        self.assertEqual(claims["aud"], "https://fcm.googleapis.com")
        f = push._b64d(firma)
        pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), push._b64d(PUB))
        pub.verify(encode_dss_signature(int.from_bytes(f[:32], "big"), int.from_bytes(f[32:], "big")),
                   f"{cab}.{cuerpo}".encode(), ec.ECDSA(hashes.SHA256()))  # lanza error si la firma no sirve

    def test_suscripcion_vencida_se_desactiva(self):
        with mock.patch("recoleccion.push.requests.post", return_value=mock.Mock(status_code=410)):
            self.assertFalse(push.enviar(self.sub, {"title": "x"}))
        self.sub.refresh_from_db()
        self.assertFalse(self.sub.activo)

    def test_avisos_escalonados_por_cercania(self):
        from django.core.cache import caches
        caches["compartido"].clear()
        UbicacionCiudadano.objects.create(usuario=self.ciudadano.usuario, latitud=5.0, longitud=-75.0)
        metros = lambda m: 5.0 + m / 111195.0  # noqa: E731  grados de latitud
        with mock.patch("recoleccion.push.requests.post", return_value=mock.Mock(status_code=201)) as post:
            push.avisar_cercanos(self.v, metros(100), -75.0)  # entra a 120 m
            push.avisar_cercanos(self.v, metros(95), -75.0)   # sigue a más de 80 m: no repite
            push.avisar_cercanos(self.v, metros(70), -75.0)   # 80 m
            push.avisar_cercanos(self.v, metros(10), -75.0)   # 40 m (una banda por vez)
        cuerpos = [d["body"] for d in self.enviados(post)]
        self.assertEqual(len(cuerpos), 3)
        self.assertIn("menos de 120 metros", cuerpos[0])
        self.assertIn("menos de 80 metros", cuerpos[1])
        self.assertIn("menos de 40 metros", cuerpos[2])

    def test_novedad_avisa_a_todos(self):
        with mock.patch("recoleccion.push.requests.post", return_value=mock.Mock(status_code=201)) as post:
            Novedad.objects.create(titulo="Cambio de horario", mensaje="El lunes festivo no hay recolección")
            Novedad.objects.create(titulo="Silenciosa", mensaje="x", notificar=False)
        self.assertEqual([d["title"] for d in self.enviados(post)], ["Novedad: Cambio de horario"])

    @override_settings(**APP)
    def test_suscribir_desde_el_navegador(self):
        c = Client()
        c.force_login(self.ciudadano.usuario)
        r = c.post(reverse("recoleccion:api_push_suscribir"), json.dumps(
            {"endpoint": "https://updates.push.services.mozilla.com/x", "keys": {"p256dh": "a", "auth": "b"}}),
            content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(SuscripcionPush.objects.filter(usuario=self.ciudadano.usuario, activo=True).count(), 2)
        c.post(reverse("recoleccion:api_push_cancelar"), "{}", content_type="application/json")
        self.assertFalse(SuscripcionPush.objects.filter(activo=True).exists())


class ImportarTests(TestCase):
    def test_importa_base_del_recolector(self):
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        User.objects.create_user("9999", password="x")  # ya existe en SIAA: no se debe tocar
        tmp = Path(tempfile.mkdtemp()) / "db.sqlite3"
        con = sqlite3.connect(tmp)
        con.executescript("""
        create table usuarios_usuario (id integer primary key, password text, last_login text, is_superuser bool,
          username text, first_name text, last_name text, email text, is_staff bool, is_active bool, date_joined text,
          identificacion text, direccion text, barrio text, municipio text, telefono text, es_conductor bool,
          es_empleado bool);
        create table empleados_empleado (id integer primary key, usuario_id int, cargo text, telefono text,
          direccion text, foto text, fecha_contratacion text, activo bool);
        create table empleados_empleadoubicacion (id integer primary key, empleado_id int, latitud real,
          longitud real, timestamp text);
        create table vehiculos_vehiculo (id integer primary key, placa text, marca text, modelo text, capacidad real,
          conductor_id int, activo bool, fecha_creacion text);
        create table vehiculos_historialubicacion (id integer primary key, vehiculo_id int, latitud real,
          longitud real, timestamp text);
        create table vehiculos_novedad (id integer primary key, titulo text, mensaje text, imagen text,
          imagen_url text, fecha_creacion text, activo bool);
        create table vehiculos_comentario (id integer primary key, usuario_id int, mensaje text, calificacion int,
          fecha_creacion text);
        create table vehiculos_pushsubscription (id integer primary key, usuario_id int, endpoint text, p256dh text,
          auth text, activo bool, user_agent text, created_at text, updated_at text);
        """)
        h = make_password("ClaveVieja-1")
        usuarios = [(1, h, None, 0, None, "Ana", "Ruiz", "", 0, 1, "2026-01-05 10:00:00+00:00", "111", "Cra 1", "Centro",
                     "Villamaría", "300", 0, 0),
                    (2, h, None, 0, None, "Juan", "Paz", "", 0, 1, "2026-01-05 10:00:00+00:00", "222", "", "", "", "", 1, 0),
                    (3, h, None, 0, None, "Eva", "Sol", "", 0, 1, "2026-01-05 10:00:00+00:00", "333", "", "", "", "", 0, 1),
                    (4, h, None, 1, None, "Jefe", "Ops", "", 1, 1, "2026-01-05 10:00:00+00:00", "444", "", "", "", "", 0, 0),
                    (5, h, None, 0, None, "Choque", "X", "", 0, 1, "2026-01-05 10:00:00+00:00", "9999", "", "", "", "", 0, 0)]
        con.executemany("insert into usuarios_usuario values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", usuarios)
        con.execute("insert into empleados_empleado values (1, 3, 'OPERADOR', '310', 'Calle 2', '', '2025-02-01', 1)")
        con.execute("insert into empleados_empleadoubicacion values (1, 1, 5.1, -75.4, '2026-03-01 08:00:00+00:00')")
        con.execute("insert into vehiculos_vehiculo values (1, 'abc123', 'Chevrolet', 'NPR', 8, 2, 1, '2026-01-06 00:00:00+00:00')")
        con.executemany("insert into vehiculos_historialubicacion values (?, 1, ?, -75.5, ?)",
                        [(i, 5 + i / 1000, f"2026-03-01 08:0{i}:00+00:00") for i in range(5)])
        con.execute("insert into vehiculos_novedad values (1, 'Festivo', 'No hay ruta', '', '', '2026-02-01 12:00:00+00:00', 1)")
        con.execute("insert into vehiculos_comentario values (1, 1, 'Excelente', 5, '2026-02-02 12:00:00+00:00')")
        con.execute("insert into vehiculos_pushsubscription values (1, 1, 'https://fcm.googleapis.com/x', 'k', 'a', 1, '', '', '')")
        con.commit()
        con.close()

        with mock.patch("recoleccion.push.requests.post") as post:
            call_command("importar_recolector", origen=str(tmp), verbosity=0, stdout=open(tmp.with_suffix(".log"), "w"))
            call_command("importar_recolector", origen=str(tmp), verbosity=0, stdout=open(tmp.with_suffix(".log"), "w"))
        post.assert_not_called()  # importar no reenvía avisos
        self.assertTrue(Client().login(username="111", password="ClaveVieja-1"))  # misma contraseña
        self.assertEqual(PerfilRecoleccion.objects.get(documento="222").tipo, "CONDUCTOR")
        emp = PerfilRecoleccion.objects.get(documento="333")
        self.assertEqual((emp.tipo, emp.cargo, emp.ubicaciones.count()), ("EMPLEADO", "OPERADOR", 1))
        jefe = User.objects.get(username="444")
        self.assertFalse(jefe.is_superuser)
        self.assertTrue(jefe.has_perm("recoleccion.view_ubicacionvehiculo"))
        self.assertFalse(PerfilRecoleccion.objects.filter(documento="9999").exists())
        v = Vehiculo.objects.get(placa="ABC123")
        self.assertEqual(v.historial.count(), 5)  # la segunda corrida no duplica
        self.assertEqual(str(v.historial.order_by("timestamp").first().timestamp.date()), "2026-03-01")
        self.assertEqual(Novedad.objects.count(), 1)
        self.assertEqual(Comentario.objects.get().calificacion, 5)
        self.assertEqual(SuscripcionPush.objects.get().usuario.username, "111")



@override_settings(**APP)
class DescargaApkTests(Base):
    def test_descarga_desde_la_web_de_recoleccion(self):
        from . import views
        tmp = Path(tempfile.mkdtemp()) / "recolectores-aquamana.apk"
        with mock.patch.object(views, "APK", tmp):
            self.assertEqual(Client().get(reverse("recoleccion:descargar_app")).status_code, 404)
            self.assertNotContains(Client().get(reverse("recoleccion:inicio")), "Descargar app para Android")
            tmp.write_bytes(b"PK-apk")
            self.assertContains(Client().get(reverse("recoleccion:inicio")), "Descargar app para Android")
            d = Client().get(reverse("recoleccion:descargar_app"))
            self.assertEqual(d["Content-Type"], "application/vnd.android.package-archive")
            self.assertEqual(b"".join(d.streaming_content), b"PK-apk")
            self.assertContains(self.cliente(self.ciudadano.usuario).get(reverse("recoleccion:mapa")),
                                "Descargar app para Android")

    def test_siaa_no_ofrece_el_apk(self):
        with self.settings(ROOT_URLCONF="config.urls", SIAA_SOLO_RECOLECCION=False):
            self.assertEqual(Client().get("/recoleccion/descargar-app/").status_code, 404)


TMP_MEDIA = tempfile.mkdtemp()
ALMACEN = dict(MEDIA_ROOT=TMP_MEDIA, STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})


@override_settings(**APP, **ALMACEN)
class PortalTests(TestCase):
    """Mi cuenta (facturas, consumos, pagos), horarios, PQRS, publicaciones y avisos en la app."""

    @classmethod
    def setUpTestData(cls):
        from facturacion.models import Factura
        call_command("cargar_demo", verbosity=0)  # con suscriptores, lecturas y facturas de ejemplo
        f = Factura.objects.exclude(estado="ANULADA").order_by("-fecha_emision").first()
        cls.s = f.suscriptor
        cls.otra = Factura.objects.exclude(suscriptor=cls.s).first()

    def setUp(self):
        self.p = perfil("8008")
        self.c = Client()
        self.c.force_login(self.p.usuario)

    def vincular(self):
        return self.c.post(reverse("recoleccion:mi_cuenta"), {"codigo": self.s.codigo, "documento": self.s.numero_documento})

    def test_vincular_cuenta_exige_documento_del_titular(self):
        r = self.c.post(reverse("recoleccion:mi_cuenta"), {"codigo": self.s.codigo, "documento": "000"})
        self.assertContains(r, "no coinciden")
        self.assertFalse(self.p.suscriptores.exists())
        self.assertRedirects(self.vincular(), reverse("recoleccion:mi_cuenta"))
        self.assertContains(self.vincular(), "ya está vinculada")
        r = self.c.get(reverse("recoleccion:mi_cuenta"))
        self.assertContains(r, f"Cuenta {self.s.codigo}")

    def test_facturas_consumos_y_pagos_solo_de_sus_cuentas(self):
        self.assertEqual(self.c.get(reverse("recoleccion:cuenta", args=[self.s.pk])).status_code, 404)
        self.vincular()
        r = self.c.get(reverse("recoleccion:cuenta", args=[self.s.pk]))
        self.assertContains(r, "Historial de consumo")
        f = self.s.facturas.exclude(estado="ANULADA").first()
        self.assertContains(r, f.numero)
        r = self.c.get(reverse("recoleccion:factura", args=[f.pk]))
        self.assertContains(r, "TOTAL A PAGAR")
        self.assertContains(r, f.numero)
        self.assertEqual(self.c.get(reverse("recoleccion:factura", args=[self.otra.pk])).status_code, 404)
        self.assertEqual(self.c.get(reverse("recoleccion:cuenta", args=[self.otra.suscriptor_id])).status_code, 404)

    def test_factura_nueva_llega_a_la_app(self):
        from facturacion.models import Factura
        from .models import Notificacion
        self.vincular()
        base = self.s.facturas.first()
        with self.captureOnCommitCallbacks(execute=True):
            nueva = Factura.objects.create(numero="APP-0001", suscriptor=self.s, periodo=base.periodo,
                                           fecha_emision=base.fecha_emision, fecha_vencimiento=base.fecha_vencimiento,
                                           total_mes=50000, total_pagar=50000, saldo=50000)
        n = Notificacion.objects.get(usuario=self.p.usuario, tipo="FACTURA")
        self.assertIn("$ 50.000", n.mensaje)
        self.assertEqual(n.url, reverse("recoleccion:factura", args=[nueva.pk]))
        self.assertContains(self.c.get(reverse("recoleccion:bandeja")), "está lista")
        self.c.get(n.url)
        n.refresh_from_db()
        self.assertTrue(n.leida)

    def test_radicar_pqrs_con_adjunto_y_recibir_respuesta(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from pqr.models import PQR
        from .models import Notificacion
        self.vincular()
        f = self.s.facturas.first()
        self.assertContains(self.c.get(reverse("recoleccion:pqrs") + f"?factura={f.pk}"), f.numero)
        r = self.c.post(reverse("recoleccion:pqrs"), {
            "tipo": "RECLAMO", "causal": "ALTO_CONSUMO", "suscriptor": self.s.pk, "factura": f.pk,
            "descripcion": "Me llegó muy alto el consumo", "telefono": "300", "direccion": "Cra 1",
            "adjunto": SimpleUploadedFile("foto.jpg", b"jpg")})
        q = PQR.objects.get(solicitud_app__usuario=self.p.usuario)
        self.assertRedirects(r, reverse("recoleccion:pqr_detalle", args=[q.pk]))
        self.assertEqual((q.suscriptor, q.factura, q.documento_solicitante), (self.s, f, "8008"))
        self.assertEqual(b"".join(self.c.get(reverse("recoleccion:pqr_adjunto", args=[q.pk])).streaming_content), b"jpg")
        otro = Client()
        otro.force_login(perfil("9090").usuario)
        self.assertEqual(otro.get(reverse("recoleccion:pqr_detalle", args=[q.pk])).status_code, 404)
        self.assertEqual(otro.get(reverse("recoleccion:pqr_adjunto", args=[q.pk])).status_code, 404)
        # la empresa responde desde SIAA
        with self.captureOnCommitCallbacks(execute=True):
            q.estado, q.respuesta, q.decision = "RESPONDIDA", "Se revisó el medidor: estaba bien.", "DESFAVORABLE"
            q.save()
        self.assertEqual(Notificacion.objects.filter(usuario=self.p.usuario, tipo="PQR").count(), 1)
        self.assertContains(self.c.get(reverse("recoleccion:pqr_detalle", args=[q.pk])), "estaba bien")
        with self.captureOnCommitCallbacks(execute=True):
            q.save()  # guardar otra vez no repite el aviso
        self.assertEqual(Notificacion.objects.filter(usuario=self.p.usuario, tipo="PQR").count(), 1)

    def test_horarios_de_su_barrio_y_publicaciones(self):
        import datetime
        from .models import RutaRecoleccion
        self.vincular()
        todos = {d: True for d, _ in RutaRecoleccion.DIAS}
        r = RutaRecoleccion.objects.create(nombre="Ruta Centro", hora_inicio=datetime.time(7), hora_fin=datetime.time(10),
                                           **todos)
        r.barrios.add(self.s.barrio)
        RutaRecoleccion.objects.create(nombre="Ruta Norte", hora_inicio=datetime.time(13), hora_fin=datetime.time(15),
                                       lunes=True)
        h = self.c.get(reverse("recoleccion:horarios"))
        self.assertContains(h, "Su barrio")
        self.assertLess(h.content.index(b"Ruta Centro"), h.content.index(b"Ruta Norte"))
        self.assertContains(self.c.get(reverse("recoleccion:mapa")), "Hoy pasa por su barrio")
        Novedad.objects.create(titulo="Jornada de reciclaje", mensaje="Sábado en el parque", notificar=False,
                               imagen_url="https://ejemplo.co/a.jpg")
        self.assertContains(self.c.get(reverse("recoleccion:publicaciones")), "Jornada de reciclaje")


@override_settings(**ALMACEN)
class PortalGestionTests(Base):
    def test_siaa_publica_horarios_y_vincula_cuentas(self):
        call_command("cargar_demo", verbosity=0)
        from suscriptores.models import Barrio, Suscriptor
        s = Suscriptor.objects.first()
        c = self.cliente(self.encargado)
        r = c.post(reverse("recoleccion:rutarecoleccion_crear"), {
            "nombre": "Ruta 1", "residuo": "ORDINARIOS", "barrios": [Barrio.objects.first().pk], "martes": "on",
            "hora_inicio": "07:00", "hora_fin": "09:00", "activa": "on"})
        self.assertEqual(r.status_code, 302, r.content[:1500])
        self.assertContains(c.get(reverse("recoleccion:rutarecoleccion_lista")), "Martes")
        r = c.post(reverse("recoleccion:perfilrecoleccion_editar", args=[self.ciudadano.pk]), {
            "tipo": "CIUDADANO", "documento": "1001", "first_name": "Nombre", "last_name": "1001", "activo": "on",
            "cuentas": f"{s.codigo}, NO-EXISTE"})
        self.assertContains(r, "No existen estas cuentas: NO-EXISTE")
        c.post(reverse("recoleccion:perfilrecoleccion_editar", args=[self.ciudadano.pk]), {
            "tipo": "CIUDADANO", "documento": "1001", "first_name": "Nombre", "last_name": "1001", "activo": "on",
            "cuentas": s.codigo, "rastrear": "on"})
        self.assertEqual(list(self.ciudadano.suscriptores.all()), [s])
        self.assertTrue(Client().login(username="1001", password="Clave-segura-123"))  # sin clave nueva no cambia
        for url in ("/recoleccion/mi-cuenta/", "/recoleccion/pqrs/", "/recoleccion/horarios/"):
            self.assertEqual(c.get(url).status_code, 404)  # el portal no existe dentro de SIAA


@override_settings(**APP)
class AppMovilTests(Base):
    """App Android de conductores y empleados: ingreso con la clave del administrador y ubicación en segundo plano."""

    def entrar(self, doc, clave="Clave-segura-123"):
        return self.post_json(Client(), reverse("recoleccion:movil_ingresar"),
                              {"documento": doc, "password": clave, "dispositivo": "Prueba"})

    def enviar(self, token, puntos):
        return Client().post(reverse("recoleccion:movil_ubicaciones"), json.dumps({"puntos": puntos}),
                             content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token}")

    def test_conductor_ingresa_y_transmite_como_su_camion(self):
        self.assertEqual(self.entrar("2002", "mala").status_code, 400)
        r = self.entrar("2002").json()
        self.assertEqual((r["tipo"], r["vehiculo"]["placa"], r["intervalo"]), ("CONDUCTOR", "ABC123", 7))
        import time
        ahora = int(time.time() * 1000)
        # 3 puntos guardados sin señal (con su hora real) + 1 inválido
        res = self.enviar(r["token"], [{"lat": 5.0, "lng": -75.0, "t": ahora - 120000},
                                       {"lat": 5.001, "lng": -75.0, "t": ahora - 60000},
                                       {"lat": 5.002, "lng": -75.0, "t": ahora}, {"lat": "x", "lng": 1}]).json()
        self.assertEqual((res["recibidos"], res["descartados"]), (3, 1))
        h = list(self.v.historial.order_by("timestamp"))
        self.assertEqual(len(h), 3)
        self.assertAlmostEqual((h[2].timestamp - h[0].timestamp).total_seconds(), 120, delta=1)
        self.assertEqual(self.enviar("token-falso", [{"lat": 1, "lng": 1}]).status_code, 401)

    def test_empleado_transmite_como_el_mismo(self):
        r = self.entrar("3003").json()
        self.assertEqual((r["tipo"], r["vehiculo"], r["intervalo"]), ("EMPLEADO", None, 10))
        self.assertEqual(self.enviar(r["token"], [{"lat": 5.1, "lng": -75.4}]).json()["recibidos"], 1)
        self.assertEqual(self.empleado.ubicaciones.count(), 1)

    def test_misma_ventana_de_ingreso_para_todos(self):
        r = self.entrar("1001").json()  # ciudadano: entra, no transmite
        self.assertEqual((r["tipo"], r["transmite"]), ("CIUDADANO", False))
        self.assertTrue(r["entrada"].startswith("/recoleccion/entrar/"))
        self.assertEqual(self.enviar(r["token"], [{"lat": 1, "lng": 1}]).status_code, 401)
        perfil("4004", "CONDUCTOR")  # conductor sin camión: entra con aviso, no transmite
        r = self.entrar("4004").json()
        self.assertEqual(r["transmite"], False)
        self.assertIn("no le ha asignado un camión", r["motivo"])

    def test_entrada_web_de_un_solo_uso(self):
        r = self.entrar("1001").json()
        c = Client()
        self.assertRedirects(c.get(r["entrada"]), reverse("recoleccion:mapa"))
        self.assertEqual(c.get(reverse("recoleccion:mapa")).status_code, 200)  # ya con la sesión iniciada
        self.assertEqual(c.cookies["en_app"].value, "1")
        otro = Client()
        self.assertRedirects(otro.get(r["entrada"]), reverse("recoleccion:ingresar"))  # no sirve dos veces
        self.assertRedirects(otro.get("/recoleccion/entrar/falsa/"), reverse("recoleccion:ingresar"))

    def test_un_usuario_por_telefono(self):
        a = self.post_json(Client(), reverse("recoleccion:movil_ingresar"),
                           {"documento": "1001", "password": "Clave-segura-123", "equipo": "tel-1"}).json()
        b = self.post_json(Client(), reverse("recoleccion:movil_ingresar"),
                           {"documento": "2002", "password": "Clave-segura-123", "equipo": "tel-1"}).json()
        estado = lambda t: Client().get(reverse("recoleccion:movil_estado"), HTTP_AUTHORIZATION=f"Bearer {t}")  # noqa: E731
        self.assertEqual(estado(a["token"]).status_code, 401)  # ingresó otra persona en el mismo teléfono
        self.assertEqual(estado(b["token"]).status_code, 200)
        c = self.post_json(Client(), reverse("recoleccion:movil_ingresar"),
                           {"documento": "2002", "password": "Clave-segura-123", "equipo": "tel-2"}).json()
        self.assertEqual(estado(b["token"]).status_code, 401)  # el conductor transmite desde un solo teléfono
        self.assertEqual(estado(c["token"]).status_code, 200)

    def test_el_administrador_bloquea_o_cambia_la_clave(self):
        token = self.entrar("2002").json()["token"]
        estado = lambda: Client().get(reverse("recoleccion:movil_estado"), HTTP_AUTHORIZATION=f"Bearer {token}")  # noqa: E731
        self.assertEqual(estado().status_code, 200)
        self.v.activo = False
        self.v.save()
        self.assertFalse(estado().json()["transmite"])  # sin camión activo: conserva la sesión pero no transmite
        self.assertEqual(self.enviar(token, [{"lat": 1, "lng": 1}]).status_code, 401)  # la app detiene el envío
        self.v.activo = True
        self.v.save()
        with self.settings(ROOT_URLCONF="config.urls", SIAA_SOLO_RECOLECCION=False):
            c = self.cliente(self.encargado)
            c.post(reverse("recoleccion:perfilrecoleccion_editar", args=[self.conductor.pk]), {
                "tipo": "CONDUCTOR", "documento": "2002", "first_name": "N", "last_name": "C",
                "password": "Clave-Nueva-2026", "activo": "on", "rastrear": "on"})
        self.assertEqual(estado().status_code, 401)
        self.assertEqual(self.entrar("2002", "Clave-Nueva-2026").status_code, 200)

    def test_cerrar_sesion(self):
        token = self.entrar("3003").json()["token"]
        Client().post(reverse("recoleccion:movil_salir"), HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(self.enviar(token, [{"lat": 1, "lng": 1}]).status_code, 401)

    def test_no_existe_en_siaa(self):
        with self.settings(ROOT_URLCONF="config.urls", SIAA_SOLO_RECOLECCION=False):
            self.assertEqual(Client().post("/recoleccion/api/movil/ingresar/").status_code, 404)

    def test_assetlinks_para_android(self):
        d = Client().get("/.well-known/assetlinks.json").json()
        self.assertEqual(d[0]["target"]["package_name"], "co.aquamana.recolectores")
