"""Pruebas integrales de SIAA: liquidación, facturación, recaudo, cartera, lecturas, API y pantallas."""
import json
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db.models import Sum
from django.test import TestCase
from django.urls import reverse

from cartera.services import crear_acuerdo
from contabilidad.models import Comprobante, CuentaContable, Movimiento
from core.models import Empresa
from facturacion.models import CargoAdicional, Factura
from facturacion.services import ErrorFacturacion, anular_factura, generar_factura
from lecturas.models import Lectura, Periodo
from operaciones.models import OrdenTrabajo
from operaciones.services import ejecutar_orden
from recaudo.models import PuntoRecaudo
from recaudo.services import ErrorRecaudo, anular_pago, registrar_pago
from suscriptores.models import Barrio, Medidor, Ruta, Suscriptor
from tarifas.calculo import liquidar, rangos
from tarifas.models import Tarifa


def saldo_cuenta(codigo):
    m = Movimiento.objects.filter(cuenta__codigo__startswith=codigo).aggregate(d=Sum("debito"), c=Sum("credito"))
    return (m["d"] or 0) - (m["c"] or 0)


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        cls.empresa = Empresa.get()
        cls.admin = User.objects.get(username="admin")
        cls.barrio = Barrio.objects.create(nombre="Centro")
        cls.ruta = Ruta.objects.create(codigo="R1", nombre="Ruta 1")
        for estrato, pct in [(1, -50), (4, 0), (5, 50)]:
            Tarifa.objects.create(nombre=f"E{estrato}", uso="RESIDENCIAL", estrato=estrato,
                                  vigente_desde="2020-01-01", cf_acueducto=10000, m3_acueducto=3000,
                                  cf_alcantarillado=5000, m3_alcantarillado=2000, porcentaje=pct)
        cls.caja = PuntoRecaudo.objects.create(nombre="Caja", tipo="CAJA")

    def suscriptor(self, estrato=4, **kw):
        s = Suscriptor.objects.create(numero_documento="1", nombre="Prueba", direccion="Calle 1", barrio=self.barrio,
                                      ruta=self.ruta, estrato=estrato, **kw)
        Medidor.objects.create(serial=f"M{s.pk}", suscriptor=s, estado="INSTALADO", lectura_inicial=100)
        return s

    def periodo(self, anio=2026, mes=1):
        return Periodo.crear(anio, mes, 15)

    def factura_con_consumo(self, s, consumo, anio=2026, mes=1):
        p = self.periodo(anio, mes)
        anterior = Lectura.objects.filter(suscriptor=s).order_by("-periodo__anio", "-periodo__mes").first()
        base = anterior.lectura_actual if anterior else 100
        Lectura.objects.create(periodo=p, suscriptor=s, lectura_actual=base + consumo)
        return generar_factura(s, p, self.admin)


class LiquidacionTests(Base):
    def test_rangos(self):
        self.assertEqual(rangos(10, self.empresa), (10, 0, 0))
        self.assertEqual(rangos(20, self.empresa), (16, 4, 0))
        self.assertEqual(rangos(40, self.empresa), (16, 16, 8))

    def test_subsidio_solo_sobre_cargo_fijo_y_basico(self):
        t = Tarifa.objects.get(estrato=1)
        lineas = liquidar(t, 20, self.empresa)
        subsidios = [l["valor"] for l in lineas if l["tipo"] == "SUBSIDIO"]
        # Acueducto: (10000 + 16*3000) * 50% ; Alcantarillado: (5000 + 16*2000) * 50%
        self.assertEqual(subsidios, [Decimal("-29000"), Decimal("-18500")])

    def test_contribucion_sobre_todo_el_servicio(self):
        t = Tarifa.objects.get(estrato=5)
        lineas = liquidar(t, 20, self.empresa, alcantarillado=False)
        contrib = [l["valor"] for l in lineas if l["tipo"] == "CONTRIBUCION"]
        self.assertEqual(contrib, [Decimal("35000")])  # (10000 + 20*3000) * 50%


class FacturacionTests(Base):
    def test_factura_y_asiento_cuadrado(self):
        s = self.suscriptor()
        f = self.factura_con_consumo(s, 20)
        self.assertEqual(f.consumo_m3, 20)
        self.assertEqual(f.total_mes, Decimal("10000") + 20 * 3000 + 5000 + 20 * 2000)
        self.assertEqual(f.total_mes, f.detalles.aggregate(t=Sum("valor"))["t"])
        self.assertTrue(f.comprobante.cuadrado)
        self.assertEqual(saldo_cuenta("1318"), f.total_mes)

    def test_no_duplica_factura_del_periodo(self):
        s = self.suscriptor()
        f = self.factura_con_consumo(s, 10)
        with self.assertRaises(ErrorFacturacion):
            generar_factura(s, f.periodo, self.admin)

    def test_promedio_sin_lectura_e_intereses_de_mora(self):
        s = self.suscriptor()
        self.factura_con_consumo(s, 10, 2026, 1)
        self.factura_con_consumo(s, 20, 2026, 2)
        f3 = generar_factura(s, self.periodo(2026, 3), self.admin)  # sin lectura -> promedio
        self.assertEqual(f3.consumo_m3, 15)
        self.assertEqual(f3.tipo_consumo, "ESTIMADO")
        self.assertTrue(f3.detalles.filter(tipo="INTERES_MORA").exists())
        self.assertEqual(f3.deuda_anterior, Factura.objects.exclude(pk=f3.pk).aggregate(t=Sum("saldo"))["t"])

    def test_cargo_adicional_y_anulacion(self):
        s = self.suscriptor()
        CargoAdicional.objects.create(suscriptor=s, concepto="Reconexión", valor=45000)
        f = self.factura_con_consumo(s, 10)
        self.assertTrue(f.detalles.filter(tipo="CARGO_ADICIONAL", valor=45000).exists())
        anular_factura(f, "Error de lectura", self.admin)
        f.refresh_from_db()
        self.assertEqual(f.estado, Factura.ANULADA)
        self.assertIsNone(CargoAdicional.objects.get().factura)
        self.assertEqual(saldo_cuenta("1318"), 0)
        self.assertEqual(Movimiento.objects.aggregate(d=Sum("debito"))["d"],
                         Movimiento.objects.aggregate(c=Sum("credito"))["c"])


class RecaudoTests(Base):
    def test_pago_fifo_y_saldo_a_favor(self):
        s = self.suscriptor()
        f1 = self.factura_con_consumo(s, 10, 2026, 1)
        f2 = self.factura_con_consumo(s, 10, 2026, 2)
        pago = registrar_pago(s, f1.total_mes + 1000, self.caja)
        f1.refresh_from_db(); f2.refresh_from_db()
        self.assertEqual(f1.estado, Factura.PAGADA)
        self.assertEqual(f2.estado, Factura.PARCIAL)
        exceso = registrar_pago(s, f2.saldo + 5000, self.caja)
        s.refresh_from_db()
        self.assertEqual(s.saldo_favor, 5000)
        self.assertEqual(exceso.abono_saldo_favor, 5000)
        # El saldo a favor se descuenta en la siguiente factura
        f3 = self.factura_con_consumo(s, 10, 2026, 3)
        self.assertTrue(f3.detalles.filter(tipo="SALDO_FAVOR", valor=-5000).exists())
        s.refresh_from_db()
        self.assertEqual(s.saldo_favor, 0)
        with self.assertRaises(ErrorRecaudo):
            anular_pago(exceso, "prueba")  # su saldo a favor ya se usó
        anular_pago(pago, "Consignación rechazada")
        f1.refresh_from_db()
        self.assertEqual(f1.saldo, f1.total_mes)
        self.assertTrue(all(c.cuadrado for c in Comprobante.objects.all()))

    def test_reconexion_automatica_al_ponerse_al_dia(self):
        s = self.suscriptor()
        f = self.factura_con_consumo(s, 10, 2025, 1)  # ya vencida
        o = OrdenTrabajo.objects.create(tipo="SUSPENSION", suscriptor=s, descripcion="mora")
        ejecutar_orden(o, "suspendido")
        s.refresh_from_db()
        self.assertEqual(s.estado, "SUSPENDIDO")
        registrar_pago(s, f.total_mes, self.caja)
        rec = s.ordenes.get(tipo="RECONEXION")
        ejecutar_orden(rec, "reconectado")
        s.refresh_from_db()
        self.assertEqual(s.estado, "ACTIVO")
        self.assertEqual(s.cargos_adicionales.get().valor, self.empresa.valor_reconexion)


class CarteraTests(Base):
    def test_acuerdo_de_pago(self):
        s = self.suscriptor()
        self.factura_con_consumo(s, 30, 2025, 1)
        self.factura_con_consumo(s, 30, 2025, 2)
        deuda = s.deuda_total
        a = crear_acuerdo(s, 3, Decimal("1.0"), Decimal("20000"), self.caja)
        self.assertEqual(a.valor_financiado, deuda - 20000)
        self.assertEqual(s.deuda_total, 0)
        self.assertEqual(a.cuotas.aggregate(t=Sum("capital"))["t"], a.valor_financiado)
        f = self.factura_con_consumo(s, 10, 2025, 3)
        self.assertTrue(f.detalles.filter(tipo="CUOTA_CAPITAL").exists())
        self.assertEqual(saldo_cuenta("1384"), a.valor_financiado - a.cuotas.get(numero=1).capital)


class LecturaTests(Base):
    def test_critica_por_desviacion_y_negativo(self):
        s = self.suscriptor()
        for mes in (1, 2, 3):
            self.factura_con_consumo(s, 10, 2026, mes)
        p = self.periodo(2026, 4)
        alta = Lectura.objects.create(periodo=p, suscriptor=s, lectura_actual=130 + 50)
        self.assertTrue(alta.requiere_critica)
        alta.lectura_actual = 100
        alta.save()
        self.assertEqual(alta.tipo_consumo, "PROMEDIO")
        self.assertEqual(alta.consumo_facturado, 10)

    def test_api_lecturas(self):
        s = self.suscriptor()
        self.periodo(2026, 1)
        r = self.client.get("/api/suscriptores/")
        self.assertEqual(r.json()[0]["lectura_anterior"], 100)
        r = self.client.post("/api/lecturas/", json.dumps({"suscriptor_id": s.codigo, "lectura_actual": 118,
                                                          "latitud": 4.6, "longitud": -74.08}),
                             content_type="application/json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["consumo"], 18)


class PantallasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_demo", verbosity=0)
        cls.admin = User.objects.get(username="admin")

    def test_todas_las_pantallas_cargan(self):
        self.client.force_login(self.admin)
        urls = ["/", "/configuracion/empresa/", "/tarifas/simulador/?tarifa=1&consumo=25&acueducto=on",
                "/lecturas/digitar/", "/lecturas/critica/", "/facturacion/generar/", "/recaudo/registrar/",
                "/recaudo/cuadre/", "/cartera/morosos/", "/cartera/edades/", "/contabilidad/balance/",
                "/reportes/consumos/", "/reportes/recaudo/", "/reportes/facturacion/", "/reportes/indicadores/",
                "/facturacion/exportar/", "/reportes/recaudo/?csv=1"]
        from core.crud import Crud
        from django.urls import get_resolver
        for patron in get_resolver().url_patterns:
            for sub in getattr(patron, "url_patterns", []):
                nombre = getattr(sub, "name", "") or ""
                if nombre.endswith("_lista") or nombre.endswith("_crear"):
                    urls.append(reverse(f"{patron.namespace}:{nombre}"))
        s = Suscriptor.objects.first()
        urls += [reverse("suscriptores:detalle", args=[s.pk]), reverse("cartera:nuevo_acuerdo", args=[s.pk])]
        for modelo, nombre in [(Factura, "facturacion:detalle"), (OrdenTrabajo, "operaciones:detalle"),
                               (Comprobante, "contabilidad:comprobante"), (CuentaContable, "contabilidad:auxiliar")]:
            urls.append(reverse(nombre, args=[modelo.objects.first().pk]))
        from cartera.models import AcuerdoPago
        from pqr.models import PQR
        from recaudo.models import Pago
        urls += [reverse("cartera:acuerdo", args=[AcuerdoPago.objects.first().pk]),
                 reverse("pqr:detalle", args=[PQR.objects.first().pk]),
                 reverse("recaudo:recibo", args=[Pago.objects.first().pk]),
                 reverse("facturacion:resumen", args=[Periodo.objects.exclude(facturas=None).first().pk]),
                 reverse("operaciones:ejecutar", args=[OrdenTrabajo.objects.filter(estado="ASIGNADA").first().pk]),
                 reverse("lecturas:revisar", args=[Lectura.objects.filter(requiere_critica=True).first().pk])]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertTrue(all(c.cuadrado for c in Comprobante.objects.all()))

    def test_permisos_por_rol(self):
        self.client.login(username="lector", password="demo12345")
        self.assertEqual(self.client.get("/lecturas/digitar/").status_code, 200)
        self.assertEqual(self.client.get("/recaudo/registrar/").status_code, 403)
        self.assertEqual(self.client.get("/contabilidad/balance/").status_code, 403)


class ConfiguracionInicialTests(TestCase):
    def test_asistente_inicial(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        from django.contrib.auth.models import User
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        admin = User.objects.get(username="admin")
        env = Path(tempfile.mkdtemp()) / ".env"
        self.client.force_login(admin)
        with mock.patch("core.inicial.configurado", return_value=False):
            self.assertEqual(self.client.get("/").status_code, 302)  # lleva al asistente
        with mock.patch("core.entorno.ENV", env), mock.patch("core.inicial.reiniciar_proceso"), \
                mock.patch.dict("os.environ", {}, clear=False):
            r = self.client.post("/configuracion-inicial/", {
                "nombre": "Aguas del Valle E.S.P.", "nit": "900123456-7", "municipio": "Valle", "departamento": "Cauca",
                "direccion": "Calle 1", "naturaleza": "PRIVADA", "clave": "ClaveNueva2026", "clave2": "ClaveNueva2026",
                "modo": "ambos", "supabase_url": "https://abcd.supabase.co", "supabase_clave_bd": "p@ss/1",
                "supabase_publishable": "sb_publishable_x"})
        self.assertEqual(r.status_code, 302)
        texto = env.read_text()
        self.assertIn("SIAA_CONFIGURADO=1", texto)
        self.assertIn("DATABASE_URL=postgresql://postgres:p%40ss%2F1@db.abcd.supabase.co:5432/postgres", texto)
        admin.refresh_from_db()
        self.assertTrue(admin.check_password("ClaveNueva2026"))
        from core.models import Empresa
        self.assertEqual(Empresa.get().marco_contable, "NIIF_PYMES")


class AlcanceYRespaldoTests(TestCase):
    def test_alcance_por_ruta_y_respaldo(self):
        import io
        import zipfile

        from django.contrib.auth.models import Permission, User

        from core.models import PerfilUsuario
        from suscriptores.models import Barrio, Ruta, Suscriptor
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        b = Barrio.objects.create(nombre="B")
        r1, r2 = Ruta.objects.create(codigo="R1", nombre="R1"), Ruta.objects.create(codigo="R2", nombre="R2")
        Suscriptor.objects.create(codigo="A1", nombre="De ruta 1", numero_documento="1", direccion="x", barrio=b, ruta=r1,
                                  estrato=1)
        Suscriptor.objects.create(codigo="A2", nombre="De ruta 2", numero_documento="2", direccion="y", barrio=b, ruta=r2,
                                  estrato=1)
        u = User.objects.create_user("lect", password="x")
        u.user_permissions.add(Permission.objects.get(codename="view_suscriptor"))
        PerfilUsuario.objects.create(usuario=u).rutas.add(r1)
        self.client.force_login(u)
        html = self.client.get("/suscriptores/suscriptor/").content.decode()
        self.assertIn("De ruta 1", html)
        self.assertNotIn("De ruta 2", html)
        z = zipfile.ZipFile(io.BytesIO(self.client.get("/respaldo/?descargar=1").content))
        contenido = z.read("suscriptores_suscriptor.csv").decode("utf-8-sig")
        self.assertIn("De ruta 1", contenido)
        self.assertNotIn("De ruta 2", contenido)
        bat = self.client.get("/respaldo/?automatico=1").content.decode()
        self.assertIn("schtasks", bat)
        token = PerfilUsuario.objects.get(usuario=u).token_respaldo
        self.client.logout()
        self.assertEqual(self.client.get(f"/respaldo/automatico/?token={token}").status_code, 200)
        self.assertEqual(self.client.get("/respaldo/automatico/?token=malo").status_code, 404)


class LicenciaTests(TestCase):
    def test_firma_vencimiento_bloqueo_y_reuso(self):
        import base64
        import datetime
        import json
        import tempfile
        from pathlib import Path
        from unittest import mock

        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        from core import licencia as L
        k = Ed25519PrivateKey.generate()
        pub = base64.b64encode(k.public_key().public_bytes_raw()).decode()

        def firmar(**cambios):
            lic = {"cliente": "aquamana", "plan": "PROFESIONAL", "inicio": "2026-01-01", "vence": "2030-01-01",
                   "estado": "ACTIVA", "emitida": datetime.datetime.now(datetime.timezone.utc).isoformat(), **cambios}
            datos = json.dumps(lic).encode()
            return json.dumps({"datos": base64.b64encode(datos).decode(), "firma": base64.b64encode(k.sign(datos)).decode()})

        archivo = Path(tempfile.mkdtemp()) / "licencia.json"
        with mock.patch.object(L, "CLAVE_PUBLICA", pub), mock.patch.object(L, "_archivo", return_value=archivo):
            self.assertEqual(L.estado()["estado"], "SIN_LICENCIA")
            viejo = firmar(emitida="2026-01-01T00:00:00+00:00")
            self.assertTrue(L.aceptar(firmar())[0])
            self.assertEqual(L.estado()["estado"], "ACTIVA")
            falsa = json.loads(firmar())
            falsa["datos"] = base64.b64encode(json.dumps({"cliente": "aquamana", "vence": "2099-01-01"}).encode()).decode()
            self.assertFalse(L.aceptar(json.dumps(falsa))[0])          # firma no coincide
            self.assertFalse(L.aceptar(viejo)[0])                       # no se puede volver a una anterior
            self.assertFalse(L.aceptar(firmar(cliente="otro"))[0])     # licencia de otro cliente
            L.aceptar(firmar(estado="BLOQUEADA"))
            self.assertEqual(L.estado()["estado"], "BLOQUEADA")
            L.aceptar(firmar(vence=(datetime.date.today() + datetime.timedelta(days=5)).isoformat()))
            self.assertEqual(L.estado()["estado"], "POR_VENCER")
            L.aceptar(firmar(vence="2026-01-02"))
            self.assertEqual(L.estado()["estado"], "VENCIDA")


class RailwaySinConfigurarTests(TestCase):
    """En Railway, si falta la conexión con Supabase, SIAA no se cae: muestra qué corregir."""

    def test_muestra_aviso(self):
        from django.test import override_settings
        with override_settings(RAILWAY_PROBLEMA="Falta la variable DATABASE_URL (la conexión de Supabase)."):
            r = self.client.get("/ingresar/")
        self.assertEqual(r.status_code, 503)
        self.assertIn("DATABASE_URL", r.content.decode())

    def test_normal_sin_problema(self):
        self.assertNotEqual(self.client.get("/ingresar/").status_code, 503)


class AdministradorVeTodoTests(TestCase):
    """El administrador ve todas las dependencias, la información sin límites y todos los módulos del menú."""

    @classmethod
    def setUpTestData(cls):
        call_command("cargar_demo", sin_demo=True, verbosity=0)

    def test_rol_administrador_sin_limites_y_menu_completo(self):
        from django.contrib.auth.models import Group

        from core.alcance import aplicar, es_administrador, limites
        from core.models import PerfilUsuario
        e = Empresa.get()
        e.servicio_aseo = e.maneja_presupuesto = e.modulo_tributos = e.modulo_planeacion = False
        e.save()
        r1 = Ruta.objects.create(codigo="R1", nombre="Uno")
        Ruta.objects.create(codigo="R2", nombre="Dos")
        gerente = User.objects.create_user("gerente", password="x12345678")
        gerente.groups.add(Group.objects.get(name="Gerente / Administrador"))
        perfil, _ = PerfilUsuario.objects.get_or_create(usuario=gerente)
        perfil.rutas.set([r1])
        gerente = User.objects.get(pk=gerente.pk)
        self.assertTrue(es_administrador(gerente))
        self.assertEqual(limites(gerente), {})
        self.assertEqual(aplicar(Ruta.objects.all(), gerente).count(), Ruta.objects.count())
        self.client.force_login(gerente)
        html = self.client.get(reverse("inicio")).content.decode()
        for seccion in ("Tarifas de aseo", "Rubros", "Predios", "Planes y seguimiento"):
            self.assertIn(seccion, html)

    def test_funcionario_comun_no_ve_modulos_apagados(self):
        u = User.objects.create_user("otro", password="x12345678")
        self.client.force_login(u)
        html = self.client.get(reverse("inicio")).content.decode()
        self.assertNotIn("Tarifas de aseo", html)


class RespaldoProgramadoTests(TestCase):
    def test_hora_por_defecto_no_falla(self):
        import datetime as dt

        from django.utils import timezone

        from core.models import ConfiguracionRespaldo
        from core.respaldos import toca
        cfg = ConfiguracionRespaldo(frecuencia="DIARIO")
        cfg.hora = "22:00"  # como queda un registro recién creado con valor de texto
        ahora = timezone.localtime().replace(hour=23, minute=0)
        self.assertTrue(toca(cfg, None, ahora))
        self.assertFalse(toca(cfg, None, ahora.replace(hour=21)))
        self.assertEqual(ConfiguracionRespaldo._meta.get_field("hora").default, dt.time(22, 0))
