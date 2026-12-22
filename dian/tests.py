import datetime
import io
from decimal import Decimal as D
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings

from facturacion.models import Factura

from . import servicios
from .models import ConfiguracionDIAN, DocumentoElectronico, Numeracion

ALM = {"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
       "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}


@override_settings(STORAGES=ALM)
class NuevosModulosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_demo", verbosity=0)

    def setUp(self):
        self.u = User.objects.get(username="admin")
        self.client.force_login(self.u)

    def test_documento_equivalente_cola_y_envio(self):
        cfg = ConfiguracionDIAN.get()
        cfg.modo, cfg.url_api = "API", "https://proveedor.ejemplo/api"
        cfg.save()
        Numeracion.objects.create(tipo="DE_SPD", prefijo="SPD", resolucion="18760000001",
                                  fecha_resolucion=datetime.date(2026, 1, 1), desde=1, hasta=1000,
                                  vigente_desde=datetime.date(2020, 1, 1), vigente_hasta=datetime.date(2030, 1, 1))
        f = Factura.objects.exclude(estado="ANULADA").first()
        f.save()  # al guardar una factura contabilizada se crea su documento electrónico
        doc = DocumentoElectronico.objects.get(factura=f, tipo="DE_SPD")
        self.assertEqual(doc.numero, "SPD1")
        self.assertEqual(doc.contenido["suscriptor"]["niu"], f.suscriptor.codigo)
        self.assertEqual(doc.estado, "PENDIENTE")
        with mock.patch.dict("os.environ", {"DIAN_PROVEEDOR_TOKEN": "t"}), \
                mock.patch("dian.servicios.requests.post", side_effect=ConnectionError("sin internet")):
            servicios.enviar_pendientes()
        doc.refresh_from_db()
        self.assertEqual(doc.estado, "PENDIENTE")  # sin conexión queda en cola
        resp = mock.Mock(status_code=200, headers={"content-type": "application/json"},
                         json=lambda: {"estado": "ACEPTADO", "cude": "abc123", "qr": "https://dian/qr"})
        with mock.patch.dict("os.environ", {"DIAN_PROVEEDOR_TOKEN": "t"}), \
                mock.patch("dian.servicios.requests.post", return_value=resp):
            servicios.enviar_pendientes()
        doc.refresh_from_db()
        self.assertEqual((doc.estado, doc.cufe), ("ACEPTADO", "abc123"))
        self.assertEqual(self.client.get(f"/dian/documento/{doc.pk}/").status_code, 200)
        r = self.client.get(f"/facturacion/factura/{f.pk}/preimpreso/")
        self.assertEqual(r["Content-Type"], "application/pdf")

    def test_migracion_csv_y_excel(self):
        csv = ("NIU;NOMBRE USUARIO;DIRECCION;ESTRATO;USO;RUTA;MEDIDOR;ULTIMA LECTURA\n"
               "900001;Ana Ruiz;Cra 1 # 2-3;2;Residencial;R9;M-1;120\n"
               "900002;Luis Paz;Cl 5 # 6-7;;Residencial;R9;;\n").encode("cp1252")
        r = self.client.post("/migracion/", {"entidad": "suscriptores",
                                             "archivo": SimpleUploadedFile("sigam.csv", csv)})
        from migracion.models import Migracion
        m = Migracion.objects.get()
        self.assertEqual(m.mapeo["codigo"], "NIU")
        self.assertEqual(m.mapeo["nombre"], "NOMBRE USUARIO")
        self.client.post(f"/migracion/{m.pk}/", {**{f"c_{k}": v for k, v in m.mapeo.items()}, "accion": "importar",
                                                 "modo": "todo"})
        m.refresh_from_db()
        self.assertEqual((m.errores, m.estado), (1, "CON_ERRORES"))  # fila 2 residencial sin estrato
        from suscriptores.models import Suscriptor
        self.assertFalse(Suscriptor.objects.filter(codigo="900001").exists())  # todo o nada
        self.client.post(f"/migracion/{m.pk}/", {**{f"c_{k}": v for k, v in m.mapeo.items()}, "accion": "importar",
                                                 "modo": "parcial"})
        s = Suscriptor.objects.get(codigo="900001")
        self.assertEqual((s.estrato, s.ruta.codigo, s.medidor_activo.serial), (2, "R9", "M-1"))
        self.assertEqual(m.filas_origen.count(), 2)  # las filas originales quedan guardadas
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Codigo cuenta", "Nombre cuenta", "Naturaleza"])
        ws.append(["110501", "Caja principal", "D"])
        b = io.BytesIO()
        wb.save(b)
        self.client.post("/migracion/", {"entidad": "cuentas", "archivo": SimpleUploadedFile("cuentas.xlsx", b.getvalue())})
        m2 = Migracion.objects.filter(entidad="cuentas").get()
        self.client.post(f"/migracion/{m2.pk}/", {**{f"c_{k}": v for k, v in m2.mapeo.items()}, "accion": "importar",
                                                  "modo": "todo"})
        m2.refresh_from_db()
        self.assertEqual(m2.estado, "IMPORTADO")

    def test_contratacion_ordenes_y_pantallas(self):
        from almacen.models import Bodega, OrdenCompra
        from contabilidad.models import Tercero
        from contratacion.models import Acta, Contrato
        t = Tercero.objects.create(documento="901", nombre="Contratista SAS")
        c = Contrato.objects.create(contratista=t, objeto="Mantenimiento", valor=D("1000000"), plazo_dias=30)
        Acta.objects.create(contrato=c, tipo="INICIO", fecha=datetime.date(2026, 2, 1))
        Acta.objects.create(contrato=c, tipo="ADICION", valor=D("200000"))
        c.refresh_from_db()
        self.assertEqual((c.estado, c.fecha_terminacion, c.valor_total),
                         ("EJECUCION", datetime.date(2026, 3, 3), D("1200000")))
        oc = OrdenCompra.objects.create(proveedor=t, bodega=Bodega.principal())
        for url in ["/contratacion/contrato/", f"/contratacion/contrato/{c.pk}/", "/contratacion/exportar/",
                    "/contratacion/itempaa/", f"/almacen/orden-compra/{oc.pk}/", "/almacen/ordencompra/",
                    "/facturacion/impresion/", "/facturacion/impresion/formato/", "/dian/documentoelectronico/",
                    "/dian/configuracion/", "/dian/numeracion/", "/migracion/", "/asistente/configurar/",
                    "/migracion/plantilla/suscriptores/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        from facturacion.models import FormatoImpresion
        fmt = FormatoImpresion.objects.first()
        self.assertEqual(self.client.get(f"/facturacion/impresion/formato/{fmt.pk}/calibracion/")["Content-Type"],
                         "application/pdf")
        from lecturas.models import Periodo
        p = Factura.objects.exclude(estado="ANULADA").first().periodo
        r = self.client.get("/facturacion/impresion/", {"periodo": p.pk, "incluir_pagadas": "on"})
        self.assertEqual(r["Content-Type"], "application/pdf")
