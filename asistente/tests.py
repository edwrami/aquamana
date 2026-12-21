from decimal import Decimal as D
from unittest import mock

from django.contrib.auth.models import Permission, User
from django.core.management import call_command
from django.test import TestCase

from suscriptores.models import Barrio

from . import herramientas as H


class AsistenteTests(TestCase):
    def setUp(self):
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        self.admin = User.objects.create_superuser("adm", "", "x")
        self.lector = User.objects.create_user("lec", password="x")
        self.lector.user_permissions.add(Permission.objects.get(codename="view_barrio"),
                                         Permission.objects.get(codename="add_consultaia"))
        for n in ("Centro", "Norte", "Sur"):
            Barrio.objects.create(nombre=n, sector="S1" if n != "Sur" else "S2")

    def test_permisos_y_consultas(self):
        tablas = {t["tabla"] for t in H.listar_tablas(self.lector)}
        self.assertEqual(tablas, {"suscriptores.barrio"})
        with self.assertRaises(H.ErrorConsulta):
            H.consultar(self.lector, "facturacion.factura")
        r = H.consultar(self.lector, "suscriptores.barrio", filtros=[{"campo": "sector", "operador": "igual",
                                                                       "valor": "S1"}], campos=["nombre"])
        self.assertEqual(r["total_registros"], 2)
        r = H.consultar(self.lector, "suscriptores.barrio", agrupar_por=["sector"], agregados=[{"funcion": "contar"}])
        self.assertEqual({f["sector"]: f["contar"] for f in r["filas"]}, {"S1": 2, "S2": 1})
        with self.assertRaises(H.ErrorConsulta):
            H.consultar(self.admin, "core.empresa", campos=["nit"], filtros=[{"campo": "x; drop", "operador": "igual",
                                                                               "valor": 1}])
        with self.assertRaises(H.ErrorConsulta):  # el usuario no puede atravesar a tablas que no ve
            H.consultar(self.lector, "suscriptores.barrio", campos=["suscriptores__nombre"])

    def test_manual(self):
        r = H.buscar_manual("cómo hago un CDP")
        self.assertIn("CDP", r[0]["seccion"])

    def test_chat_simulado(self):
        self.client.force_login(self.lector)
        self.assertEqual(self.client.get("/asistente/").status_code, 200)
        with mock.patch("asistente.ia.preguntar", return_value=("Hay 3 barrios.", {}, "Prueba", [], [10, 5], None)):
            j = self.client.post("/asistente/preguntar/", {"pregunta": "¿Cuántos barrios hay?"}).json()
        self.assertEqual(j["respuesta"], "Hay 3 barrios.")
        self.assertEqual(self.client.get("/ayuda/").status_code, 200)
        self.assertEqual(self.client.get("/ayuda/?q=conciliación").status_code, 200)
        self.assertEqual(self.client.get("/ayuda/07_presupuesto/").status_code, 200)
