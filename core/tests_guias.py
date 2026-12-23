"""Ayuda en cada pantalla, revisión del sistema y guía por rol."""
import datetime
import re

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import Resolver404, resolve

from core import diagnostico, guias


class GuiasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_demo", verbosity=0)

    def setUp(self):
        self.admin = User.objects.get(username="admin")
        self.client.force_login(self.admin)

    def test_todas_las_revisiones_corren_sin_error(self):
        for modulo, revisiones in diagnostico.REVISIONES.items():
            for _app, funcion in revisiones:
                with self.subTest(revision=funcion.__name__):
                    for a in funcion() or []:
                        self.assertIn(a["nivel"], ("danger", "warning", "info"))
                        if a["url"]:
                            resolve(a["url"].split("?")[0])  # el enlace «Corregir» existe

    def test_enlaces_de_roles_y_guias(self):
        for nombre, r in guias.ROLES.items():
            for _t, url in r["pasos"]:
                with self.subTest(rol=nombre, url=url):
                    resolve(url)
        roles_demo = set(Group.objects.values_list("name", flat=True))
        self.assertTrue(set(guias.ROLES) <= roles_demo | {"Recolección (camiones y ciudadanos)"})

    def test_panel_de_ayuda_en_cada_pantalla(self):
        contenido = self.client.get("/").content.decode()
        rutas = {g["prefijo"] for g in guias.G} | set(re.findall(r'href="(/[a-z][^"#?]*/)"', contenido))
        for ruta in sorted(rutas):
            with self.subTest(ruta=ruta):
                r = self.client.get("/ayuda/pantalla/", {"ruta": ruta})
                self.assertEqual(r.status_code, 200)
                self.assertContains(r, "Su rol")
        self.assertContains(self.client.get("/"), 'id="btnAyudaPantalla"')

    def test_avisa_lo_que_falta_antes_de_que_falle(self):
        from contabilidad.models import VigenciaFiscal
        from django.core.cache import cache
        VigenciaFiscal.objects.filter(anio=datetime.date.today().year).delete()
        cache.clear()
        r = self.client.get("/ayuda/pantalla/", {"ruta": "/nomina/periodonomina/"})
        self.assertContains(r, "salario mínimo")
        self.assertContains(self.client.get("/"), "Revisión del sistema")

    def test_usuario_con_rol_ve_su_guia_y_solo_sus_modulos(self):
        u = User.objects.create_user("cajero2", password="x")
        u.groups.add(Group.objects.get(name="Tesorería / Caja"))
        self.client.force_login(u)
        r = self.client.get("/ayuda/pantalla/", {"ruta": "/recaudo/registrar/"})
        self.assertContains(r, "Registre los pagos del día")
        self.assertEqual(diagnostico.revisar(u, ["nomina", "talento", "pqr"]), [])  # no ve avisos de módulos ajenos
        sin_rol = User.objects.create_user("nuevo", password="x")
        self.client.force_login(sin_rol)
        self.assertContains(self.client.get("/ayuda/pantalla/", {"ruta": "/"}), "no tiene rol")

    @override_settings(ROOT_URLCONF="recoleccion.urls_app", SIAA_SOLO_RECOLECCION=True)
    def test_ayuda_de_la_app_publica(self):
        self.client.logout()
        r = self.client.get("/recoleccion/ayuda/")
        self.assertContains(r, "Quiero que me avise cuando el camión esté cerca")
