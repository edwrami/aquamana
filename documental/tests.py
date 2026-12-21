import datetime
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from core.models import Dependencia, PerfilUsuario
from core.utils import sumar_dias_habiles

from .models import Documento, Expediente, Radicado, Subserie, TipoTramite


@override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
                             "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class DocumentalTests(TestCase):
    def setUp(self):
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        self.dep = Dependencia.objects.create(codigo="A90", nombre="Archivo")
        self.otra = Dependencia.objects.create(codigo="J90", nombre="Jurídica", solo_sus_registros=True)
        self.u = User.objects.create_superuser("adm", "", "x")

    def test_festivos_en_plazos(self):
        # Viernes 27 mar 2026 + 5 hábiles: lunes 30, mar 31, mié 1 abr, (jue 2 y vie 3 santos), lun 6, mar 7
        self.assertEqual(sumar_dias_habiles(datetime.date(2026, 3, 27), 5), datetime.date(2026, 4, 7))

    def test_radicado_numero_y_vencimiento(self):
        t = TipoTramite.objects.get(dias_habiles=15, nombre__startswith="Derecho")
        with mock.patch("django.utils.timezone.now",
                        return_value=timezone.make_aware(datetime.datetime(2026, 12, 21, 10))):
            r = Radicado.objects.create(tipo="E", remitente="Juan", dependencia=self.dep, asunto="Petición", tramite=t)
        self.assertTrue(r.numero.startswith(f"{timezone.localdate().year}-E-"))
        self.assertEqual(r.vencimiento, datetime.date(2027, 1, 14))  # 25 dic y 1 y 11 ene festivos
        r2 = Radicado.objects.create(tipo="E", remitente="Ana", dependencia=self.dep, asunto="Otra", tramite=t)
        self.assertEqual(int(r2.numero[-6:]), int(r.numero[-6:]) + 1)

    def test_expediente_documento_huella_y_filtro(self):
        sub = Subserie.objects.first()
        e = Expediente.objects.create(nombre="Contrato 01", dependencia=self.dep, subserie=sub, anio=2026)
        self.assertEqual(e.codigo, f"A90-{sub.serie.codigo}.{sub.codigo}-2026-0001")
        d = Documento(expediente=e, tipo_documental="Contrato", asunto="Firmado", folios=3)
        d.archivo.save("c.pdf", ContentFile(b"hola"), save=False)
        d.save()
        self.assertEqual(d.huella, "b221d9dbb083a7f33428d7c2a3c3198ae925614d70210e28716ccaa7cd4ddb79")
        self.assertEqual(e.folios, 3)
        # Funcionario de una dependencia restringida no ve los radicados de otra
        f = User.objects.create_user("jur", password="x")
        PerfilUsuario.objects.create(usuario=f, dependencia=self.otra)
        f.groups.add(self.otra.grupo)
        from django.contrib.auth.models import Permission
        self.otra.grupo.permissions.add(Permission.objects.get(codename="view_radicado"))
        Radicado.objects.create(tipo="E", remitente="X", dependencia=self.dep, asunto="Ajeno")
        Radicado.objects.create(tipo="E", remitente="Y", dependencia=self.otra, asunto="Propio")
        self.client.force_login(f)
        html = self.client.get("/documental/bandeja/").content.decode()
        self.assertIn("Propio", html)
        self.assertNotIn("Ajeno", html)

    def test_pantallas(self):
        self.client.force_login(self.u)
        sub = Subserie.objects.first()
        e = Expediente.objects.create(nombre="Exp", dependencia=self.dep, subserie=sub)
        r = Radicado.objects.create(tipo="E", remitente="Juan", dependencia=self.dep, asunto="Prueba")
        from .models import Transferencia
        t = Transferencia.objects.create(tipo="PRIMARIA", dependencia=self.dep)
        for url in ["/documental/bandeja/", "/documental/radicar/", f"/documental/radicado/{r.pk}/",
                    f"/documental/radicado/{r.pk}/rotulo/", f"/documental/expediente/{e.pk}/", "/documental/trd/",
                    f"/documental/transferencia/{t.pk}/", "/documental/expediente/", "/documental/serie/",
                    "/documental/tipotramite/", "/documental/prestamo/", "/documental/expediente/nuevo/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
