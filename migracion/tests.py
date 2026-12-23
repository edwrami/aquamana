import datetime
import io
import zipfile
from decimal import Decimal as D

import openpyxl
from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase

from core.models import Dependencia, PerfilUsuario

from . import servicios
from .lector import documento, estrato, fecha, hojas, numero, periodo
from .models import Migracion
from .plantillas import TODOS_LOS_SINONIMOS, consejo, detectar


def excel(hojas_datos):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nombre, filas in hojas_datos.items():
        ws = wb.create_sheet(nombre)
        for f in filas:
            ws.append(f)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


SUSCRIPTORES = [["EMPRESA DE SERVICIOS PÚBLICOS - SIGAM"], ["Listado de usuarios a 31/12/2025"], [],
                ["NIU", "NOMBRE USUARIO", "DIRECCION", "BARRIO", "ESTRATO", "USO", "RUTA"],
                ["900001", "Ana Ruiz", "Cra 1 # 2-3", "Centro", "Estrato 2", "Residencial", "R1"],
                ["900002", "Luis Paz", "Cl 5 # 6-7", "Centro", "III", "RES", "R1"],
                ["900003", "Tienda La 5", "Cl 5 # 8-1", "Centro", "", "Comercial", "R1"],
                ["TOTAL USUARIOS", "3", None, None, None, None, None]]
CARTERA = [["Código", "Saldo cartera", "Periodo"], ["900001", "$ 150.000", "Diciembre 2025"],
           ["900002", "(0)", "2025-12"], ["900003", "1.250.000,50", "202512"], ["TOTAL", "1.400.000,50", ""]]


class LectorTests(TestCase):
    def test_encuentra_titulos_y_descarta_totales(self):
        h = hojas("usuarios.xlsx", excel({"Usuarios": SUSCRIPTORES}), TODOS_LOS_SINONIMOS)[0]
        self.assertEqual(h["fila_titulos"], 4)
        self.assertEqual(len(h["filas"]), 3)
        self.assertEqual(h["descartadas"], 1)

    def test_csv_con_titulos_repetidos_entre_paginas(self):
        csv = ("Codigo cuenta;Nombre cuenta\n110505;Caja\nCodigo cuenta;Nombre cuenta\n111005;Bancos\n"
               "Página 1 de 2;\n").encode("cp1252")
        h = hojas("puc.csv", csv, TODOS_LOS_SINONIMOS)[0]
        self.assertEqual([f["Codigo cuenta"] for f in h["filas"]], ["110505", "111005"])
        self.assertEqual(h["descartadas"], 2)

    def test_zip_con_varios_archivos(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("exportes/cuentas.csv", "Cuenta;Nombre\n110505;Caja\n")
            z.writestr("exportes/usuarios.xlsx", excel({"Hoja1": SUSCRIPTORES}))
            z.writestr("__MACOSX/._basura", "x")
        self.assertEqual(sorted(h["archivo"] for h in hojas("todo.zip", b.getvalue(), TODOS_LOS_SINONIMOS)),
                         ["cuentas.csv", "usuarios.xlsx"])

    def test_valores_como_los_exporta_sigam(self):
        self.assertEqual(documento("900.123.456-7"), "900123456")
        self.assertEqual(documento("1053123456.0"), "1053123456")
        self.assertEqual((estrato("Estrato 3"), estrato("III"), estrato("E2"), estrato("")), (3, 3, 2, None))
        self.assertEqual((periodo("Enero 2026"), periodo("01/2026"), periodo("202601"), periodo("ENE-26")),
                         ((2026, 1), (2026, 1), (2026, 1), (2026, 1)))
        self.assertEqual((numero("(1.500)"), numero("1.250.000,50"), numero("$ 150.000")),
                         (D("-1500"), D("1250000.50"), D("150000")))
        self.assertEqual(fecha("15-ENE-2026"), datetime.date(2026, 1, 15))
        with self.assertRaises(ValueError):
            estrato("7")


class DeteccionTests(TestCase):
    def test_reconoce_cada_tipo(self):
        casos = [
            (["NIU", "NOMBRE USUARIO", "DIRECCION", "ESTRATO", "USO"], "suscriptores"),
            (["Código", "Saldo cartera", "Periodo"], "cartera"),
            (["Cedula", "Primer nombre", "Primer apellido", "Cargo", "Sueldo", "Fecha ingreso"], "empleados"),
            (["Cuenta", "Nombre", "Débito", "Crédito"], "saldos"),
            (["Codigo cuenta", "Nombre cuenta", "Naturaleza"], "cuentas"),
            (["Placa", "Descripción", "Grupo", "Costo histórico"], "activos"),
            (["NIT", "Razón social", "Dirección"], "terceros"),
        ]
        for columnas, esperado in casos:
            with self.subTest(columnas=columnas):
                self.assertEqual(detectar(columnas)[0], esperado)

    def test_une_nombres_partidos(self):
        ent, _, mapeo = detectar(["Cedula", "Primer nombre", "Segundo nombre", "Primer apellido", "Segundo apellido",
                                  "Cargo", "Sueldo", "Fecha ingreso"])
        self.assertEqual(mapeo["nombre"], ["Primer nombre", "Segundo nombre", "Primer apellido", "Segundo apellido"])

    def test_consejos(self):
        self.assertIn("estrato", consejo("Uso residencial sin estrato"))
        self.assertIn("suscriptores", consejo("No existe el suscriptor 1: migre primero"))


class MigracionTests(TestCase):
    def setUp(self):
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        self.admin = User.objects.create_superuser("adm", "", "x")
        self.client.force_login(self.admin)

    def subir(self, archivos, **extra):
        return self.client.post("/migracion/", {"entidad": "auto", "actualizar": "on", **extra,
                                                "archivos": [SimpleUploadedFile(n, c) for n, c in archivos]})

    def test_migracion_total_en_un_excel_con_varias_hojas(self):
        from facturacion.models import Factura
        from suscriptores.models import Suscriptor
        # la cartera viene primero en el libro: SIAA la ordena después de los suscriptores
        r = self.subir([("sigam.xlsx", excel({"Cartera": CARTERA, "Usuarios": SUSCRIPTORES}))])
        lote = servicios.LoteMigracion.objects.get()
        self.assertRedirects(r, f"/migracion/lote/{lote.pk}/")
        self.assertEqual([m.entidad for m in servicios.partes_ordenadas(lote)], ["suscriptores", "cartera"])
        self.assertEqual(self.client.get(f"/migracion/lote/{lote.pk}/").status_code, 200)
        self.client.post(f"/migracion/lote/{lote.pk}/", {"accion": "validar", "modo": "todo"})
        lote.refresh_from_db()
        self.assertEqual(lote.estado, "VALIDADO")  # la cartera se validó contra los suscriptores del mismo lote
        self.assertFalse(Suscriptor.objects.exists())  # validar no guarda
        self.client.post(f"/migracion/lote/{lote.pk}/", {"accion": "importar", "modo": "todo"})
        lote.refresh_from_db()
        self.assertEqual(lote.estado, "IMPORTADO")
        self.assertEqual(Suscriptor.objects.get(codigo="900002").estrato, 3)
        self.assertEqual(sorted(Factura.objects.values_list("saldo", flat=True)), [D("150000"), D("1250000.50")])
        cartera = [m for m in lote.partes.all() if m.entidad == "cartera"][0]
        c = servicios.cuadre(cartera)
        self.assertEqual(c["valores"][0]["archivo"], D("1400000.50"))  # igual al total del informe de SIGAM
        self.assertEqual(cartera.descartadas, 1)

    def test_por_partes_con_errores_y_consejo(self):
        malas = [r[:] for r in SUSCRIPTORES]
        malas[5][4] = ""  # Luis Paz residencial sin estrato
        r = self.subir([("usuarios.xlsx", excel({"Usuarios": malas}))])
        m = Migracion.objects.get()
        self.assertRedirects(r, f"/migracion/lote/{m.lote_id}/")
        datos = {f"c_{k}": (servicios.SEP.join(v) if isinstance(v, list) else v) for k, v in m.mapeo.items()}
        self.client.post(f"/migracion/{m.pk}/", {**datos, "accion": "importar", "modo": "todo"})
        m.refresh_from_db()
        self.assertEqual((m.estado, m.errores), ("CON_ERRORES", 1))
        p = self.client.get(f"/migracion/{m.pk}/")
        self.assertContains(p, "Escriba el estrato")
        csv = self.client.get(f"/migracion/{m.pk}/errores/").content.decode()
        self.assertIn("Cómo corregirlo", csv)
        self.client.post(f"/migracion/{m.pk}/", {**datos, "accion": "importar", "modo": "parcial"})
        m.refresh_from_db()
        self.assertEqual((m.estado, m.creados), ("IMPORTADO", 2))

    def test_saldos_que_no_cuadran(self):
        from contabilidad.models import CuentaContable
        a, b = CuentaContable.objects.filter(acepta_movimiento=True).values_list("codigo", flat=True)[:2]
        r = self.subir([("balance.xlsx", excel({"Balance": [["Cuenta", "Nombre", "Débito", "Crédito"],
                                                            [a, "Uno", "1000", ""], [b, "Dos", "", "900"]]}))])
        m = Migracion.objects.get()
        self.assertEqual(m.entidad, "saldos")
        servicios.procesar(m, False)
        f = m.filas_origen.first()
        self.assertIn("no cuadra", f.error)
        self.assertIn("balance de prueba completo", consejo(f.error))

    def test_llave_repetida_con_datos_distintos(self):
        self.subir([("t.csv", "NIT;Razón social\n800100;Uno SAS\n800100;Otro nombre\n".encode())])
        m = Migracion.objects.get()
        servicios.procesar(m, False)
        self.assertIn("se repite", m.filas_origen.get(numero=3).error)


class PorDependenciaTests(TestCase):
    def setUp(self):
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        self.dep = Dependencia.objects.get(grupo__name="Talento humano y nómina")
        self.th = User.objects.create_user("rrhh", password="x")
        self.th.groups.add(Group.objects.get(name="Talento humano y nómina"))
        self.th.user_permissions.add(*__import__("django.contrib.auth.models", fromlist=["Permission"]).Permission
                                     .objects.filter(content_type__app_label="migracion"))
        PerfilUsuario.objects.update_or_create(usuario=self.th, defaults={"dependencia": self.dep})
        self.client.force_login(self.th)

    def test_cada_dependencia_carga_lo_suyo(self):
        from nomina.models import Empleado
        self.assertEqual(sorted(servicios.permitidas(self.th)), ["empleados", "terceros"])
        emp = excel({"Personal": [["Cédula", "Primer nombre", "Primer apellido", "Cargo", "Sueldo", "Fecha ingreso"],
                                  ["1053", "Ana", "Ruiz", "Auxiliar", "1.800.000", "01/02/2024"]]})
        self.client.post("/migracion/", {"entidad": "auto", "actualizar": "on",
                                         "archivos": [SimpleUploadedFile("nomina.xlsx", emp)]})
        m = Migracion.objects.get()
        self.assertEqual((m.entidad, m.dependencia), ("empleados", self.dep))
        servicios.procesar(m, True, usuario=self.th)
        e = Empleado.objects.get(tercero__documento="1053")
        self.assertEqual((e.tercero.nombre, e.dependencia, e.salario), ("Ana Ruiz", self.dep, D("1800000")))
        # no puede cargar lo de otras dependencias
        with self.assertRaises(ValueError):
            servicios.cargar("suscriptores", SimpleUploadedFile("u.xlsx", excel({"U": SUSCRIPTORES})), self.th)
        # un archivo de suscriptores se reconoce entre lo que sí puede, con aviso de poca seguridad
        self.client.post("/migracion/", {"entidad": "auto", "archivos": [SimpleUploadedFile("u.xlsx", excel({"U": SUSCRIPTORES}))]})
        self.assertLess(Migracion.objects.latest("pk").confianza, 70)

    def test_solo_ve_sus_cargas_y_no_pisa_lo_de_otros(self):
        from contabilidad.models import Tercero
        admin = User.objects.create_superuser("adm", "", "x")
        servicios.cargar("terceros", SimpleUploadedFile("t.csv", "NIT;Razón social\n800100;Original SAS\n".encode()), admin)
        ajena = Migracion.objects.get()
        servicios.procesar(ajena, True, usuario=admin)
        self.assertEqual(self.client.get(f"/migracion/{ajena.pk}/").status_code, 404)
        self.client.post("/migracion/", {"entidad": "terceros",
                                         "archivos": [SimpleUploadedFile("t2.csv", "NIT;Razón social\n800100;Cambiado\n".encode())]})
        m = Migracion.objects.exclude(pk=ajena.pk).get()
        self.assertFalse(m.actualizar)  # no marcó «actualizar»
        servicios.procesar(m, True, usuario=self.th)
        m.refresh_from_db()
        self.assertEqual((m.sin_cambios, Tercero.objects.get(documento="800100").nombre), (1, "Original SAS"))
        g = servicios.guia(self.th)
        self.assertEqual([p["clave"] for p in g["pasos"]], ["terceros", "empleados"])
        self.assertContains(self.client.get("/migracion/"), "Guía de la migración")


class ComplementarTests(TestCase):
    def setUp(self):
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        self.admin = User.objects.create_superuser("adm", "", "x")

    def test_un_archivo_completa_los_datos_de_otro(self):
        from suscriptores.models import Suscriptor
        # 1. listado sin uso ni estrato (como el reporte real): SIAA avisa y las filas nuevas fallan
        sin_estrato = "Matricula;Nombre Suscriptor;Direccion\n7001;Ana Ruiz;Cra 1\n7002;Tienda 5;Cl 5\n".encode()
        m1, _ = servicios.cargar("auto", SimpleUploadedFile("Report.csv", sin_estrato), self.admin)
        self.assertTrue(any("estrato ni uso" in a for a in servicios.advertencias(m1)))
        # 2. listado de estratos y usos: aún no existen los suscriptores → error claro
        estratos = "Matricula;Uso;Estrato\n7001;Residencial;2\n7002;Comercial;\n".encode()
        m2, _ = servicios.cargar("suscriptores", SimpleUploadedFile("estratos.csv", estratos), self.admin)
        self.assertTrue(any("Solo podrá actualizar" in a for a in servicios.advertencias(m2)))
        servicios.procesar(m2, False)
        self.assertEqual(m2.errores, 2)
        # 3. se cargan los suscriptores; después el archivo de estratos ya puede completarlos
        lote = servicios.cargar_lote([SimpleUploadedFile("a.csv", "Matricula;Nombre Suscriptor;Direccion;Uso;Estrato\n"
                                                                    "7001;Ana Ruiz;Cra 1;Residencial;3\n7002;Tienda 5;Cl 5;Comercial;\n".encode())],
                                     self.admin)
        servicios.procesar_lote(lote, True)
        servicios.procesar(m2, True)  # ahora sí: solo actualiza uso y estrato
        m2.refresh_from_db()
        self.assertEqual((m2.estado, m2.actualizados), ("IMPORTADO", 2))
        a = Suscriptor.objects.get(codigo="7001")
        self.assertEqual((a.nombre, a.direccion, a.estrato), ("Ana Ruiz", "Cra 1", 2))  # nombre y dirección intactos

    def test_lote_une_archivos_del_mismo_tipo_por_la_matricula(self):
        from suscriptores.models import Suscriptor
        nombres = "Matricula;Nombre Suscriptor;Direccion\n8001;Ana Ruiz;Cra 1\n8002;Tienda 5;Cl 5\n".encode()
        estratos = "Matricula;Uso;Estrato\n8001;Residencial;2\n8002;Comercial;\n".encode()
        lote = servicios.cargar_lote([SimpleUploadedFile("Report.csv", nombres),
                                      SimpleUploadedFile("estratos.csv", estratos)], self.admin)
        self.assertEqual([m.entidad for m in servicios.partes_ordenadas(lote)], ["suscriptores", "suscriptores"])
        servicios.procesar_lote(lote, False)
        lote.refresh_from_db()
        self.assertEqual(lote.estado, "VALIDADO")  # ninguno sirve solo; juntos sí
        servicios.procesar_lote(lote, True)
        a, b = Suscriptor.objects.get(codigo="8001"), Suscriptor.objects.get(codigo="8002")
        self.assertEqual((a.nombre, a.estrato, b.uso, b.direccion), ("Ana Ruiz", 2, "COMERCIAL", "Cl 5"))
