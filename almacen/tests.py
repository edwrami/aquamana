"""Pruebas de almacén, tesorería, presupuesto y contabilidad (ejecutar: python manage.py test almacen)."""
import datetime
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase

from contabilidad.management.commands.cargar_catalogo import cargar
from contabilidad.models import Comprobante, PeriodoContable, Tercero, VigenciaFiscal, digito_verificacion
from contabilidad.services import PeriodoCerrado, cerrar_ejercicio, cuenta, registrar, saldo_cuenta
from core.models import Empresa
from operaciones.models import Material, MovimientoInventario
from presupuesto import services as ppto
from presupuesto.models import Rubro
from tesoreria import services as tes
from tesoreria.models import ConceptoRetencion, CuentaBancaria, CuentaPorPagar
from tesoreria.semillas import cargar_conceptos

from . import services
from .models import Activo, Bodega, DocumentoAlmacen, Existencia, GrupoActivo, ItemDocumento

HOY = datetime.date(2026, 6, 15)


class Base(TestCase):
    def setUp(self):
        e = Empresa.get()
        e.marco_contable, e.maneja_presupuesto, e.responsable_iva = "CGN_EMPRESAS", False, False
        e.agente_retencion, e.agente_reteiva = True, False
        e.save()
        cargar("CGN_EMPRESAS")
        VigenciaFiscal.objects.create(anio=2026, uvt=D("52374"))
        cargar_conceptos()
        self.u = User.objects.create_superuser("t", "", "x")
        self.bodega = Bodega.principal()
        self.prov = Tercero.objects.create(documento="900123456", nombre="Tubos SAS", tipo_persona="JURIDICA")
        self.tubo = Material.objects.create(codigo="T1", nombre="Tubo PVC", unidad="M")
        from contabilidad.services import cuenta
        self.banco = CuentaBancaria.objects.create(banco="Banco", numero="1", cuenta_contable=cuenta("BANCOS"))

    def entrada(self, cantidad, costo, iva=D("0"), conceptos=(), tercero=None, rp=None):
        d = DocumentoAlmacen.objects.create(tipo="ENTRADA_COMPRA", bodega=self.bodega, tercero=tercero or self.prov,
                                            factura_proveedor="FV-1", fecha=HOY, registro_presupuestal=rp)
        d.conceptos_retencion.set(conceptos)
        ItemDocumento.objects.create(documento=d, material=self.tubo, cantidad=cantidad, costo_unitario=costo,
                                     iva_pct=iva)
        return services.aprobar(d, self.u)

    def salida(self, cantidad):
        d = DocumentoAlmacen.objects.create(tipo="SALIDA_CONSUMO", bodega=self.bodega, dependencia="Operaciones",
                                            fecha=HOY)
        ItemDocumento.objects.create(documento=d, material=self.tubo, cantidad=cantidad)
        return services.aprobar(d, self.u)

    def cuadrado(self, comp):
        self.assertIsNotNone(comp)
        self.assertEqual(comp.total_debito, comp.total_credito)


class AlmacenTests(Base):
    def test_promedio_ponderado_y_existencias(self):
        self.entrada(D("10"), D("100"))
        self.entrada(D("10"), D("200"))
        self.tubo.refresh_from_db()
        self.assertEqual(self.tubo.costo_unitario, D("150"))
        s = self.salida(D("5"))
        self.tubo.refresh_from_db()
        self.assertEqual(self.tubo.stock, D("15"))
        self.assertEqual(s.items.first().costo_unitario, D("150"))
        self.assertEqual(Existencia.cantidad_en(self.tubo, self.bodega), D("15"))
        self.cuadrado(s.comprobante)

    def test_no_permite_salida_sin_existencia(self):
        self.entrada(D("2"), D("100"))
        with self.assertRaises(ValidationError):
            self.salida(D("3"))
        self.tubo.refresh_from_db()
        self.assertEqual(self.tubo.stock, D("2"))

    def test_compra_causa_cxp_con_retencion_e_iva_al_costo(self):
        compras = ConceptoRetencion.objects.get(codigo="RF-COMPRAS")
        d = self.entrada(D("100"), D("10000"), iva=D("19"), conceptos=[compras])
        cxp = d.cuenta_por_pagar
        self.assertEqual(cxp.subtotal, D("1000000"))
        self.assertEqual(cxp.iva, D("190000"))
        self.assertEqual(cxp.total_retenciones, D("25000"))  # 2,5 % (base > 10 UVT)
        self.assertEqual(cxp.neto_pagar, D("1165000"))
        self.cuadrado(cxp.comprobante)
        self.tubo.refresh_from_db()
        self.assertEqual(self.tubo.costo_unitario, D("11900"))  # no responsable de IVA: IVA al costo
        self.assertEqual(saldo_cuenta("151401"), D("1190000"))

    def test_retencion_no_aplica_bajo_base_minima(self):
        compras = ConceptoRetencion.objects.get(codigo="RF-COMPRAS")
        d = self.entrada(D("40"), D("10000"), conceptos=[compras])  # 400.000 < 10 UVT
        self.assertEqual(d.cuenta_por_pagar.total_retenciones, D("0"))

    def test_anular_entrada_reversa_kardex_y_cxp(self):
        d = self.entrada(D("10"), D("100"))
        services.anular(d, self.u, "error")
        self.tubo.refresh_from_db()
        self.assertEqual(self.tubo.stock, D("0"))
        d.cuenta_por_pagar.refresh_from_db()
        self.assertEqual(d.cuenta_por_pagar.estado, "ANULADA")

    def test_toma_fisica_genera_ajustes(self):
        self.entrada(D("10"), D("100"))
        toma = services.iniciar_toma(self.bodega)
        it = toma.items.get()
        it.cantidad_contada = D("8")
        it.save()
        docs = services.aplicar_toma(toma, self.u)
        self.assertEqual(docs[0].tipo, "AJUSTE_NEG")
        self.tubo.refresh_from_db()
        self.assertEqual(self.tubo.stock, D("8"))

    def test_traslado_entre_bodegas(self):
        self.entrada(D("10"), D("100"))
        b2 = Bodega.objects.create(codigo="B2", nombre="Planta")
        d = DocumentoAlmacen.objects.create(tipo="TRASLADO", bodega=self.bodega, bodega_destino=b2, fecha=HOY)
        ItemDocumento.objects.create(documento=d, material=self.tubo, cantidad=D("4"))
        services.aprobar(d, self.u)
        self.assertEqual(Existencia.cantidad_en(self.tubo, b2), D("4"))
        self.assertEqual(Existencia.cantidad_en(self.tubo, self.bodega), D("6"))
        self.tubo.refresh_from_db()
        self.assertEqual(self.tubo.costo_unitario, D("100"))

    def test_depreciacion_linea_recta(self):
        from contabilidad.services import cuenta
        g = GrupoActivo.objects.create(nombre="Cómputo", vida_util_meses=12, cuenta_activo=cuenta("1670"))
        a = Activo.objects.create(placa="A1", nombre="PC", grupo=g, costo=D("1200000"),
                                  fecha_inicio_uso=datetime.date(2026, 1, 1))
        dep = services.depreciar(2026, 1, self.u)
        self.assertEqual(dep.total, D("100000"))
        self.cuadrado(dep.comprobante)
        with self.assertRaises(services.ErrorAlmacen):
            services.depreciar(2026, 1, self.u)
        a.refresh_from_db()
        self.assertEqual(a.valor_en_libros, D("1100000"))


class TesoreriaTests(Base):
    def test_pago_parcial_y_total(self):
        cxp = tes.causar_cxp(CuentaPorPagar(tipo="SERVICIO", tercero=self.prov, fecha=HOY, documento_soporte="F1",
                                            descripcion="Mantenimiento", cuenta_debito=cuenta("7540"),
                                            subtotal=D("1000000")),
                             conceptos=[ConceptoRetencion.objects.get(codigo="RF-SERVICIOS")], usuario=self.u)
        self.assertEqual(cxp.total_retenciones, D("40000"))
        e1 = tes.registrar_egreso(self.prov, self.banco, [(cxp, D("500000"))], "Abono", fecha=HOY, usuario=self.u)
        cxp.refresh_from_db()
        self.assertEqual(cxp.estado, "PARCIAL")
        tes.registrar_egreso(self.prov, self.banco, [(cxp, D("460000"))], "Saldo", fecha=HOY, usuario=self.u)
        cxp.refresh_from_db()
        self.assertEqual(cxp.estado, "PAGADA")
        with self.assertRaises(tes.ErrorTesoreria):
            tes.registrar_egreso(self.prov, self.banco, [(cxp, D("1"))], "Extra", fecha=HOY, usuario=self.u)
        tes.anular_egreso(e1, self.u)
        cxp.refresh_from_db()
        self.assertEqual(cxp.estado, "PARCIAL")

    def test_no_declarante_tarifa_mayor_y_autorretenedor_exento(self):
        pn = Tercero.objects.create(documento="1010", nombre="Juan", tipo_persona="NATURAL", tipo_documento="CC",
                                    declarante_renta=False)
        serv = ConceptoRetencion.objects.get(codigo="RF-SERVICIOS")
        r = tes.calcular_retenciones(pn, D("1000000"), D("0"), [serv], HOY)
        self.assertEqual(r[0][3], D("60000"))
        auto = Tercero.objects.create(documento="800", nombre="Auto SA", autorretenedor=True)
        self.assertEqual(tes.calcular_retenciones(auto, D("1000000"), D("0"), [serv], HOY), [])

    def test_digito_verificacion(self):
        self.assertEqual(digito_verificacion("800197268"), "4")


class PresupuestoTests(Base):
    def setUp(self):
        super().setUp()
        e = Empresa.get()
        e.maneja_presupuesto = True
        e.save()
        self.rubro = Rubro.objects.create(anio=2026, codigo="2.1.2", nombre="Materiales", tipo="GASTO",
                                          apropiacion_inicial=D("5000000"))

    def test_cadena_cdp_rp_obligacion_pago(self):
        with self.assertRaises(ppto.ErrorPresupuestal):
            ppto.expedir_cdp(2026, "Exceso", [(self.rubro, D("6000000"))], self.u)
        cdp = ppto.expedir_cdp(2026, "Compra tubería", [(self.rubro, D("2000000"))], self.u)
        self.assertEqual(self.rubro.saldo_disponible, D("3000000"))
        with self.assertRaises(ppto.ErrorPresupuestal):
            ppto.registrar_rp(cdp, self.prov, "x", [(self.rubro, D("2500000"))])
        rp = ppto.registrar_rp(cdp, self.prov, "Compra", [(self.rubro, D("1190000"))])
        with self.assertRaises(tes.ErrorTesoreria):  # sin RP no se causa
            self.entrada(D("10"), D("100"))
        d = self.entrada(D("100"), D("10000"), iva=D("19"), rp=rp)
        cxp = d.cuenta_por_pagar
        self.assertEqual(self.rubro.obligaciones, D("1190000"))
        tes.registrar_egreso(self.prov, self.banco, [(cxp, cxp.neto_pagar)], "Pago", fecha=HOY, usuario=self.u)
        self.assertEqual(self.rubro.pagos, D("1190000"))
        fila = next(f for f in ppto.ejecucion_gastos(2026) if f["rubro"] == self.rubro)
        self.assertEqual(fila["saldo"], D("3000000"))
        self.assertEqual(fila["cxp"], D("0"))

    def test_traslado_debe_cuadrar(self):
        from presupuesto.models import LineaModificacion, Modificacion
        r2 = Rubro.objects.create(anio=2026, codigo="2.1.3", nombre="Servicios", tipo="GASTO")
        m = Modificacion.objects.create(anio=2026, tipo="TRASLADO", acto_administrativo="Res. 1")
        LineaModificacion.objects.create(modificacion=m, rubro=self.rubro, contracredito=D("1000000"))
        LineaModificacion.objects.create(modificacion=m, rubro=r2, credito=D("900000"))
        with self.assertRaises(ppto.ErrorPresupuestal):
            ppto.aprobar_modificacion(m)
        m.lineas.filter(rubro=r2).update(credito=D("1000000"))
        ppto.aprobar_modificacion(m)
        self.assertEqual(r2.definitiva, D("1000000"))
        self.assertEqual(self.rubro.definitiva, D("4000000"))


class ContabilidadTests(Base):
    def test_cierre_del_ejercicio(self):
        registrar("DIARIO", "Ingreso", [("CAJA", 1000, 0), ("INGRESO_ACUEDUCTO", 0, 1000)], fecha=HOY)
        registrar("DIARIO", "Gasto", [("GASTO_GENERAL", 400, 0), ("CAJA", 0, 400)], fecha=HOY)
        c = cerrar_ejercicio(2026, self.u)
        self.cuadrado(c)
        self.assertEqual(saldo_cuenta("3230"), D("600"))
        self.assertEqual(saldo_cuenta("4"), D("0"))

    def test_periodo_cerrado_bloquea(self):
        PeriodoContable.objects.create(anio=2026, mes=6, cerrado=True)
        with self.assertRaises(PeriodoCerrado):
            registrar("DIARIO", "x", [("CAJA", 1, 0), ("INGRESO_ACUEDUCTO", 0, 1)], fecha=HOY)


class PantallasTests(Base):
    """Abre cada pantalla de los módulos nuevos y verifica que responda sin errores."""

    def test_pantallas(self):
        from django.urls import reverse
        d = self.entrada(D("5"), D("1000"))
        e = Empresa.get()
        e.maneja_presupuesto = True
        e.save()
        self.client.force_login(self.u)
        rubro = Rubro.objects.create(anio=2026, codigo="1", nombre="Gastos", tipo="GASTO", apropiacion_inicial=D("1000"))
        cdp = ppto.expedir_cdp(2026, "x", [(rubro, D("100"))], self.u)
        rp = ppto.registrar_rp(cdp, self.prov, "x", [(rubro, D("50"))])
        from presupuesto.models import Modificacion
        from tesoreria.models import Conciliacion
        mod = Modificacion.objects.create(anio=2026, tipo="TRASLADO", acto_administrativo="R1")
        conc = Conciliacion.objects.create(cuenta_bancaria=self.banco, anio=2026, mes=6)
        from contabilidad.services import cuenta as cta
        g = GrupoActivo.objects.create(nombre="G", cuenta_activo=cta("1670"))
        a = Activo.objects.create(placa="P1", nombre="PC", grupo=g, costo=D("1000"))
        toma = services.iniciar_toma(self.bodega)
        nombres = [
            "almacen:documentoalmacen_lista", "almacen:tipos", "almacen:material_lista", "almacen:existencias",
            "almacen:tomafisica_lista", "almacen:nueva_toma", "almacen:bodega_lista", "almacen:activo_lista",
            "almacen:grupoactivo_lista", "almacen:depreciacion_lista", "almacen:depreciar", "almacen:activo_crear",
            "tesoreria:cuentaporpagar_lista", "tesoreria:nueva_cxp", "tesoreria:egreso_lista", "tesoreria:nuevo_egreso",
            "tesoreria:recibocaja_lista", "tesoreria:nuevo_recibo", "tesoreria:conciliacion_lista",
            "tesoreria:conciliacion_crear", "tesoreria:cuentabancaria_lista", "tesoreria:conceptoretencion_lista",
            "tesoreria:certificado", "tesoreria:programacion",
            "presupuesto:rubro_lista", "presupuesto:cdp_lista", "presupuesto:nuevo_cdp",
            "presupuesto:registropresupuestal_lista", "presupuesto:modificacion_lista", "presupuesto:modificacion_crear",
            "presupuesto:ejecucion_gastos", "presupuesto:ejecucion_ingresos", "presupuesto:importar",
            "presupuesto:consolidar", "presupuesto:ejecucioningreso_lista",
            "contabilidad:comprobante_lista", "contabilidad:nota", "contabilidad:periodos", "contabilidad:catalogo",
            "contabilidad:diario", "contabilidad:mayor", "contabilidad:situacion", "contabilidad:resultados",
            "contabilidad:auxiliar_tercero", "contabilidad:tercero_lista", "contabilidad:vigenciafiscal_lista",
            "contabilidad:cuentaparametro_lista", "contabilidad:cuentacontable_lista", "contabilidad:balance", "inicio",
        ] + ["almacen:nuevo_" + t.lower() for t, _ in DocumentoAlmacen.TIPOS]
        urls = [reverse(n) for n in nombres] + [
            reverse("almacen:documento", args=[d.pk]), reverse("almacen:kardex", args=[self.tubo.pk]),
            reverse("almacen:toma", args=[toma.pk]), reverse("almacen:activo", args=[a.pk]),
            reverse("tesoreria:cxp", args=[d.cuenta_por_pagar_id]) if d.cuenta_por_pagar_id else reverse("inicio"),
            reverse("tesoreria:nuevo_egreso") + f"?tercero={self.prov.pk}",
            reverse("tesoreria:conciliacion", args=[conc.pk]),
            reverse("tesoreria:certificado") + f"?tercero={self.prov.pk}&anio=2026",
            reverse("presupuesto:cdp", args=[cdp.pk]), reverse("presupuesto:rp", args=[rp.pk]),
            reverse("presupuesto:nuevo_rp", args=[cdp.pk]), reverse("presupuesto:modificacion", args=[mod.pk]),
            reverse("contabilidad:auxiliar_tercero") + f"?tercero={self.prov.pk}",
            reverse("contabilidad:diario") + "?csv=1", reverse("contabilidad:mayor") + "?csv=1",
        ]
        for url in urls:
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 200, url)
