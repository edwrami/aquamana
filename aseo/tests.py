import datetime
from decimal import Decimal as D

from django.contrib.auth.models import Permission, User
from django.core.management import call_command
from django.test import TestCase

from contabilidad.models import Tercero
from core.models import Auditoria, Dependencia, Empresa
from suscriptores.models import Barrio, Ruta, Suscriptor

from .calculo import liquidar
from .models import Aforo, PrestadorAseo, TarifaAseo


class AseoTests(TestCase):
    def setUp(self):
        call_command("cargar_demo", "--sin-demo", verbosity=0)
        e = Empresa.get()
        e.servicio_aseo = True
        e.save()
        self.prestador = PrestadorAseo.objects.create(nombre="Propio", propio=True)
        TarifaAseo.objects.create(prestador=self.prestador, nombre="E2", uso="RESIDENCIAL", estrato=2,
                                  vigente_desde=datetime.date(2026, 1, 1), ccs=D("2000"), clus=D("1000"),
                                  cbls=D("3000"), crt=D("80000"), cdf=D("30000"), ctl=D("10000"),
                                  trbl=D("0.01"), trlu=D("0.01"), trna=D("0.08"), porcentaje=D("-40"))
        barrio = Barrio.objects.create(nombre="Centro")
        ruta = Ruta.objects.create(codigo="R1", nombre="Ruta 1")
        self.s = Suscriptor.objects.create(nombre="Ana", numero_documento="1", direccion="C1", barrio=barrio,
                                           ruta=ruta, uso="RESIDENCIAL", estrato=2, servicio_acueducto=False,
                                           servicio_alcantarillado=False, servicio_aseo=True)

    def test_liquidacion_propia(self):
        l = {x["tipo"]: x["valor"] for x in liquidar(self.s, datetime.date(2026, 6, 30))}
        self.assertEqual(l["CF_ASE"], D("6000"))           # CCS + CLUS + CBLS
        self.assertEqual(l["VAR_ASE"], D("12000"))         # 120.000 $/t × 0,10 t
        self.assertEqual(l["SUBSIDIO"], D("-7200"))        # 40 % de 18.000

    def test_aforo_y_tercero(self):
        Aforo.objects.create(suscriptor=self.s, tipo="AFORO", toneladas_mes=D("1"))
        self.prestador.propio = False
        self.prestador.tercero = Tercero.objects.create(documento="900", nombre="Aseo SAS")
        self.prestador.save()
        lineas = liquidar(self.s, datetime.date(2026, 6, 30))
        self.assertTrue(all(x["tipo"] == "ASEO_TERCERO" for x in lineas))
        var = next(x for x in lineas if "recolección" in x["concepto"])
        self.assertEqual(var["valor"], D("122400"))       # (0,01+0,01+1) t × 120.000


class DependenciaTests(TestCase):
    def test_dependencia_crea_grupo_y_auditoria(self):
        d = Dependencia.objects.create(codigo="900", nombre="Gestión documental")
        self.assertEqual(d.grupo.name, "Gestión documental")
        u = User.objects.create_superuser("adm", "", "x")
        self.client.force_login(u)
        p = Permission.objects.get(codename="view_suscriptor")
        r = self.client.post(f"/configuracion/dependencias/{d.pk}/", {"codigo": "900", "nombre": "Archivo",
                                                                     "perm": [p.pk], "activa": "on"})
        self.assertEqual(r.status_code, 302)
        d.refresh_from_db()
        self.assertEqual(list(d.grupo.permissions.all()), [p])
        self.assertEqual(d.grupo.name, "Archivo")
        self.assertTrue(Auditoria.objects.filter(modelo="core.Dependencia", accion="M", usuario="adm").exists())
        for url in ("/configuracion/dependencias/", "/configuracion/usuarios/", "/configuracion/usuarios/nuevo/",
                    "/configuracion/auditoria/", "/aseo/informe/", "/aseo/tarifaaseo/", "/configuracion/dependencias/nueva/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
