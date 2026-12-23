import datetime
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from contabilidad.models import Tercero, VigenciaFiscal
from core.models import Empresa
from core.utils import redondear
from nomina import services as nomina
from nomina.models import Empleado, PeriodoNomina

from . import services
from .forms import AusenciaForm
from .models import Ausencia, Cargo, Contrato, EntregaDotacion, HojaVida


class TalentoTests(TestCase):
    def setUp(self):
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        e = Empresa.get()
        e.maneja_presupuesto = False
        e.save()
        self.u = User.objects.create_superuser("adm", "", "x")
        t = Tercero.objects.create(documento="2002", nombre="Ana Gómez", tipo_documento="CC", tipo_persona="NATURAL",
                                   es_empleado=True)
        self.cargo = Cargo.objects.create(codigo="407", denominacion="Auxiliar administrativo", plazas=2,
                                          salario_asignado=D("2000000"), funciones="Archivar\nAtender usuarios")
        self.emp = Empleado.objects.create(tercero=t, cargo="Auxiliar", salario=D("2000000"), cargo_planta=self.cargo,
                                           fecha_ingreso=datetime.date(2025, 1, 1))
        self.p = PeriodoNomina.objects.create(anio=2026, mes=3, fecha_pago=datetime.date(2026, 3, 31))
        self.vig = VigenciaFiscal.de(datetime.date(2026, 3, 1))

    def ausencia(self, tipo, ini, fin, **k):
        a = Ausencia.objects.create(empleado=self.emp, tipo=tipo, fecha_inicio=ini, fecha_fin=fin, **k)
        services.aprobar(a, self.u)
        return a

    def test_incapacidad_general_dias_empleador_y_eps(self):
        a = self.ausencia("INC_GENERAL", datetime.date(2026, 3, 2), datetime.date(2026, 3, 6))
        dia = D("2000000") / 30
        por_dia = min(max(dia * services.DOS_TERCIOS, self.vig.smmlv / 30), dia)
        self.assertEqual(a.dias, 5)
        self.assertEqual(a.valor_empleador, redondear(por_dia * 2))
        self.assertEqual(a.valor_entidad, redondear(por_dia * 3))
        nov = services.enviar_a_nomina(a, self.p)
        self.assertEqual(nov.concepto.codigo, "INCAPACIDAD")
        self.assertEqual(nov.dias_no_laborados, 5)
        self.assertEqual(nov.valor, redondear(por_dia * 5))
        a.refresh_from_db()
        self.assertEqual(a.estado, "EN_NOMINA")
        with self.assertRaises(services.ErrorTalento):
            services.enviar_a_nomina(a, self.p)
        nomina.liquidar_periodo(self.p, self.u)
        lineas = {l.concepto.codigo: l.valor for l in self.p.liquidaciones.get().lineas.select_related("concepto")}
        self.assertEqual(lineas["SALARIO"], redondear(dia * 25))
        self.assertEqual(lineas["INCAPACIDAD"], redondear(por_dia * 5))

    def test_prorroga_mas_de_90_dias_paga_la_mitad(self):
        a = self.ausencia("INC_GENERAL", datetime.date(2026, 3, 2), datetime.date(2026, 3, 3), es_prorroga=True,
                          dias_previos=95)
        self.emp.salario = D("9000000")
        dia = D("9000000") / 30
        self.assertEqual(services.valor_dia(a, 96, dia, self.vig.smmlv / 30), dia * services.MITAD)
        self.assertEqual(a.valor_empleador, 0)  # la prórroga la paga toda la EPS

    def test_vacaciones_descuentan_dias_habiles_y_suman_disfrutados(self):
        # 2 al 20 de marzo de 2026: 15 días hábiles (lunes a viernes, sin festivos ese tramo)
        a = self.ausencia("VACACIONES", datetime.date(2026, 3, 2), datetime.date(2026, 3, 20))
        self.assertEqual(a.dias_habiles, 15)
        self.assertEqual(a.fecha_regreso, datetime.date(2026, 3, 24))  # el lunes 23 es festivo (San José)
        services.enviar_a_nomina(a, self.p)
        self.emp.refresh_from_db()
        self.assertEqual(self.emp.dias_vacaciones_disfrutados, 15)
        nomina.liquidar_periodo(self.p, self.u)
        lineas = {l.concepto.codigo: l.valor for l in self.p.liquidaciones.get().lineas.select_related("concepto")}
        self.assertEqual(lineas["VACACIONES"], D("1000000"))
        self.assertEqual(lineas["SALARIO"] + lineas["VACACIONES"], D("2000000"))

    def test_ausencia_que_cruza_dos_periodos(self):
        a = self.ausencia("LIC_NO_REMUNERADA", datetime.date(2026, 3, 28), datetime.date(2026, 4, 3))
        nov = services.enviar_a_nomina(a, self.p)
        self.assertEqual(nov.dias_no_laborados, 3)  # 28, 29 y 30 (el 31 no cuenta en mes de 30 días)
        self.assertEqual(nov.valor, 0)
        a.refresh_from_db()
        self.assertEqual(a.estado, "APROBADA")
        abril = PeriodoNomina.objects.create(anio=2026, mes=4, fecha_pago=datetime.date(2026, 4, 30))
        self.assertEqual(services.enviar_a_nomina(a, abril).dias_no_laborados, 3)
        a.refresh_from_db()
        self.assertEqual(a.estado, "EN_NOMINA")

    def test_fuera_del_periodo_y_sin_aprobar(self):
        a = Ausencia.objects.create(empleado=self.emp, tipo="INC_LABORAL", fecha_inicio=datetime.date(2026, 5, 4),
                                    fecha_fin=datetime.date(2026, 5, 5))
        with self.assertRaises(services.ErrorTalento):
            services.enviar_a_nomina(a, self.p)  # no aprobada
        services.aprobar(a, self.u)
        with self.assertRaises(services.ErrorTalento):
            services.enviar_a_nomina(a, self.p)  # mayo no está en marzo
        self.assertEqual(a.valor_entidad, redondear(D("2000000") / 30 * 2))  # ARL al 100 %

    def test_febrero_completa_30_dias(self):
        self.assertEqual(len(services.dias_comerciales(datetime.date(2026, 2, 20), datetime.date(2026, 2, 28))), 11)
        self.assertEqual(len(services.dias_comerciales(datetime.date(2026, 1, 1), datetime.date(2026, 1, 31))), 30)

    def test_no_permite_ausencias_cruzadas(self):
        self.ausencia("VACACIONES", datetime.date(2026, 3, 2), datetime.date(2026, 3, 13))
        f = AusenciaForm(data={"empleado": self.emp.pk, "tipo": "INC_GENERAL", "fecha_inicio": "2026-03-10",
                               "fecha_fin": "2026-03-11", "dias_previos": 0})
        self.assertFalse(f.is_valid())
        self.assertIn("Se cruza", str(f.errors))

    def test_libro_de_vacaciones(self):
        v = services.libro_vacaciones(self.emp, datetime.date(2026, 6, 30))
        self.assertEqual(v["periodos"], 1)
        self.assertEqual(v["causados"], D("22.50"))  # 540 días de 360: 540 × 15 / 360

    def test_planta_y_dotacion(self):
        self.assertEqual(self.cargo.ocupadas, 1)
        self.assertEqual(self.cargo.vacantes, 1)
        hoy = datetime.date(2026, 4, 15)
        pendientes, ventana = services.pendientes_dotacion(hoy)
        self.assertIn(self.emp, pendientes)
        self.assertEqual(ventana[1], datetime.date(2026, 4, 30))
        EntregaDotacion.objects.create(empleado=self.emp, fecha=datetime.date(2026, 4, 10), elementos="Camisa")
        self.assertNotIn(self.emp, services.pendientes_dotacion(hoy)[0])

    def test_pantallas(self):
        self.client.force_login(self.u)
        HojaVida.objects.create(empleado=self.emp, fecha_nacimiento=datetime.date(1990, 3, 5))
        Contrato.objects.create(empleado=self.emp, numero="C-1", tipo="FIJO", salario=D("2000000"),
                                fecha_inicio=datetime.date(2026, 1, 1), fecha_fin=datetime.date(2026, 12, 31))
        a = self.ausencia("VACACIONES", datetime.date(2026, 3, 2), datetime.date(2026, 3, 6))
        urls = [reverse("talento:tablero"), reverse("talento:ficha", args=[self.emp.pk]),
                reverse("talento:certificado", args=[self.emp.pk]) + "?dirigido=Banco&incluir_salario=on",
                reverse("talento:vacaciones"), reverse("talento:planta"),
                reverse("talento:manual_funciones", args=[self.cargo.pk]), reverse("talento:ausencia", args=[a.pk]),
                reverse("talento:exportar"), reverse("nomina:empleado_lista")]
        for nombre in ("cargo", "hojavida", "familiar", "estudio", "experiencia", "documentoempleado", "contrato",
                       "ausencia", "examenmedico", "eventosst", "entregadotacion", "actividad", "participacion",
                       "evaluacion", "procesodisciplinario"):
            urls += [reverse(f"talento:{nombre}_lista"), reverse(f"talento:{nombre}_crear")]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
        r = self.client.post(reverse("talento:ausencia", args=[a.pk]), {"accion": "nomina", "periodo": self.p.pk})
        self.assertEqual(r.status_code, 302)
        a.refresh_from_db()
        self.assertEqual(a.estado, "EN_NOMINA")

    def test_permisos(self):
        sin = User.objects.create_user("x", "", "x")
        self.client.force_login(sin)
        self.assertEqual(self.client.get(reverse("talento:tablero")).status_code, 403)
        self.assertEqual(self.client.get(reverse("talento:ausencia_lista")).status_code, 403)

    def test_alerta_examen_mira_el_ultimo(self):
        from .models import ExamenMedico
        hoy = datetime.date(2026, 6, 1)
        ExamenMedico.objects.create(empleado=self.emp, tipo="INGRESO", fecha=datetime.date(2025, 1, 1),
                                    proximo=datetime.date(2026, 1, 1))
        self.assertEqual(len(services.alertas(hoy)["examenes"]), 1)
        ExamenMedico.objects.create(empleado=self.emp, tipo="PERIODICO", fecha=datetime.date(2026, 1, 5),
                                    proximo=datetime.date(2027, 1, 5))
        al = services.alertas(hoy)
        self.assertEqual(al["examenes"], [])
        self.assertEqual(al["sin_examen_ingreso"], [])
