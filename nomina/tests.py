import datetime
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase

from contabilidad.models import Tercero
from core.models import Empresa

from . import services
from .models import ConceptoNomina, Empleado, Novedad, PeriodoNomina


class NominaTests(TestCase):
    def setUp(self):
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        e = Empresa.get()
        e.maneja_presupuesto = False
        e.save()
        self.u = User.objects.create_superuser("adm", "", "x")
        t = Tercero.objects.create(documento="1001", nombre="Pedro Pérez", tipo_documento="CC", tipo_persona="NATURAL",
                                   es_empleado=True)
        self.emp = Empleado.objects.create(tercero=t, cargo="Fontanero", area="OPERATIVA", salario=D("2000000"),
                                           fecha_ingreso=datetime.date(2025, 1, 1))
        self.p = PeriodoNomina.objects.create(anio=2026, mes=3, fecha_pago=datetime.date(2026, 3, 31))

    def valores(self, liq):
        return {l.concepto.codigo: l.valor for l in liq.lineas.select_related("concepto")}

    def test_liquidacion_mensual_salario_bajo(self):
        services.liquidar_periodo(self.p, self.u)
        liq = self.p.liquidaciones.get()
        v = self.valores(liq)
        self.assertEqual(v["SALARIO"], D("2000000"))
        self.assertEqual(v["AUX_TRANSPORTE"], D("249095"))
        self.assertEqual(v["SALUD"], D("80000"))
        self.assertEqual(v["PENSION"], D("80000"))
        self.assertNotIn("FSP", v)
        self.assertNotIn("RETEFUENTE", v)
        self.assertEqual(liq.neto, D("2089095"))
        self.assertEqual(v["SALUD_EMPR"], D("170000"))
        self.assertEqual(v["PENSION_EMPR"], D("240000"))
        self.assertEqual(v["ARL"], D("10440"))
        self.assertEqual(v["PROV_CESANTIAS"], D("187350"))
        self.assertEqual(v["PROV_VACACIONES"], D("83400"))
        comp = services.contabilizar(self.p, self.u)
        self.assertEqual(comp.total_debito, comp.total_credito)
        self.assertEqual(services.generar_pagos(self.p, self.u), 1)
        liq.refresh_from_db()
        self.assertEqual(liq.cuenta_por_pagar.neto_pagar, D("2089095"))

    def test_retencion_y_fsp_salario_alto(self):
        self.emp.salario = D("15000000")
        self.emp.save()
        services.liquidar_periodo(self.p, self.u)
        v = self.valores(self.p.liquidaciones.get())
        self.assertEqual(v["FSP"], D("150000"))
        self.assertNotIn("AUX_TRANSPORTE", v)
        # base gravable 10.237.500 = 195,469 UVT → (195,469 − 150) × 28 % + 10 UVT = 22,7314 UVT
        self.assertEqual(v["RETEFUENTE"], D("1190532"))

    def test_horas_extras_y_ausencia(self):
        services.cargar_conceptos()
        Novedad.objects.create(periodo=self.p, empleado=self.emp, concepto=ConceptoNomina.objects.get(codigo="HED"),
                               cantidad=D("10"))
        Novedad.objects.create(periodo=self.p, empleado=self.emp,
                               concepto=ConceptoNomina.objects.get(codigo="LIBRANZA"),
                               valor=D("50000"), dias_no_laborados=D("2"))
        services.liquidar_periodo(self.p, self.u)
        liq = self.p.liquidaciones.get()
        v = self.valores(liq)
        self.assertEqual(liq.dias, D("28"))
        self.assertEqual(v["HED"], D("113636"))  # 2.000.000 / 220 × 1,25 × 10
        self.assertEqual(v["LIBRANZA"], D("50000"))
