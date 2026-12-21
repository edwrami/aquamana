import datetime
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase

from coactivo import services as cobro
from coactivo.models import Actuacion, ObligacionEspecial, Proceso
from contabilidad.models import Tercero
from contabilidad.services import cuenta
from tesoreria.models import CuentaBancaria

from . import services
from .models import Establecimiento, ParametrosTributarios, Predio, TarifaPredial


class TributosTests(TestCase):
    def setUp(self):
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        self.u = User.objects.create_superuser("adm", "", "x")
        self.t = Tercero.objects.create(documento="555", nombre="Rosa Gómez", tipo_documento="CC", tipo_persona="NATURAL")
        self.banco = CuentaBancaria.objects.create(banco="Banco", numero="9", cuenta_contable=cuenta("BANCOS"))
        ParametrosTributarios.objects.create(anio=2026, sobretasa_ambiental_por_mil=D("1.5"),
                                             sobretasa_bomberil_pct=D("5"), descuento_pronto_pago_pct=D("10"),
                                             fecha_limite_descuento=datetime.date(2026, 12, 31),
                                             fecha_vencimiento_predial=datetime.date(2026, 6, 30),
                                             fecha_vencimiento_ica=datetime.date(2026, 4, 30))
        TarifaPredial.objects.create(anio=2026, destino="HABITACIONAL", tarifa_por_mil=D("6"))

    def test_predial_con_descuento(self):
        p = Predio.objects.create(codigo_catastral="000100010001", direccion="Cra 1", propietario=self.t,
                                  avaluo=D("100000000"), anio_avaluo=2026)
        l = services.liquidar_predial(p, 2026, self.u)
        self.assertEqual(l.impuesto, D("600000"))
        self.assertEqual(l.sobretasa_ambiental, D("150000"))
        self.assertEqual(l.sobretasa_bomberil, D("30000"))
        self.assertEqual(l.total, D("780000"))
        self.assertEqual(l.comprobante.total_debito, l.comprobante.total_credito)
        valor, desc, _ = services.valor_a_pagar(l, datetime.date(2026, 12, 1))
        self.assertEqual(desc, D("60000"))
        services.pagar(l, self.banco, datetime.date(2026, 12, 1), self.u)
        l.refresh_from_db()
        self.assertEqual(l.estado, "PAGADA")
        with self.assertRaises(services.ErrorTributo):
            services.liquidar_predial(p, 2026, self.u)

    def test_ica_avisos(self):
        e = Establecimiento.objects.create(contribuyente=self.t, nombre="Tienda", direccion="C1", actividad="4711",
                                           tarifa_por_mil=D("7"))
        l = services.declarar_ica(e, 2026, D("50000000"), D("5000000"), D("20000"), self.u)
        self.assertEqual(l.impuesto, D("315000"))
        self.assertEqual(l.avisos, D("47250"))
        self.assertEqual(l.total, D("315000") + D("47250") + D("15750") - D("20000"))

    def test_cobro_y_otras_carteras(self):
        p = Proceso.objects.create(deudor="Rosa", documento="555", titulo="Factura X", capital=D("100000"),
                                   fecha_titulo=datetime.date(2026, 1, 15))
        self.assertEqual(p.prescribe, datetime.date(2031, 1, 15))
        a = Actuacion.objects.create(proceso=p, tipo="MANDAMIENTO", fecha=datetime.date(2026, 3, 2))
        self.assertEqual(a.vence, datetime.date(2026, 3, 24))  # 15 hábiles: festivo 23 de marzo
        p.refresh_from_db()
        self.assertEqual(p.etapa, "MANDAMIENTO")
        Actuacion.objects.create(proceso=p, tipo="NOTIFICACION_PERSONAL", fecha=datetime.date(2026, 4, 10))
        self.assertEqual(p.prescribe, datetime.date(2031, 4, 10))  # la notificación interrumpe la prescripción
        Actuacion.objects.create(proceso=p, tipo="PAGO", valor=D("40000"))
        self.assertEqual(p.saldo, D("60000"))
        ob = cobro.crear_obligacion(ObligacionEspecial(tipo="PRESTAMO", tercero=self.t, concepto="Préstamo",
                                                       vencimiento=datetime.date(2026, 12, 31), valor=D("500000"),
                                                       cuenta_ingreso=cuenta("BANCOS")), self.u)
        cobro.abonar(ob, D("500000"), self.banco, datetime.date(2026, 6, 1), self.u)
        ob.refresh_from_db()
        self.assertEqual(ob.estado, "PAGADA")

    def test_pantallas_nuevas(self):
        from core.models import Empresa
        e = Empresa.get()
        e.modulo_tributos = e.modulo_planeacion = True
        e.save()
        from planeacion.models import Plan
        plan = Plan.objects.create(nombre="Plan 2024-2027", anio_inicio=2024, anio_fin=2027)
        from nomina.models import PeriodoNomina
        pn = PeriodoNomina.objects.create(anio=2026, mes=1, fecha_pago=datetime.date(2026, 1, 31))
        self.client.force_login(self.u)
        urls = ["/reportes/gerencia/", "/reportes/entes/", "/presupuesto/pac/", "/tributos/predio/",
                "/tributos/liquidacion/", "/tributos/predial/liquidar/", "/tributos/ica/declarar/",
                f"/planeacion/plan/{plan.pk}/seguimiento/", "/planeacion/meta/", "/planeacion/proyecto/",
                "/coactivo/proceso/", "/coactivo/otras/nueva/", "/coactivo/obligacionespecial/",
                f"/nomina/periodo/{pn.pk}/", "/nomina/empleado/", "/nomina/conceptonomina/", "/nomina/novedad/nuevo/",
                "/contabilidad/centrocosto/", "/sincronizacion/"]
        for c, _, t in __import__("reportes.entes", fromlist=["INFORMES"]).INFORMES:
            urls.append(f"/reportes/entes/?informe={c}&anio=2026&periodo=1")
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200, url)
