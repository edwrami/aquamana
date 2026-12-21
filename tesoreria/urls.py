from django.urls import path

from core.crud import Crud

from . import views
from .forms import ConciliacionForm
from .models import Conciliacion, ConceptoRetencion, CuentaBancaria, CuentaPorPagar, Egreso, ReciboCaja

app_name = "tesoreria"
bancos = Crud(CuentaBancaria, columnas=["banco", "tipo", "numero", "nombre", "cuenta_contable", "activa"],
              busqueda=["banco", "numero", "nombre"], filtros=["tipo", "activa"], relacionados=["cuenta_contable"])
retenciones = Crud(ConceptoRetencion, columnas=["codigo", "nombre", "impuesto", "base_minima_uvt",
                                                "tarifa_declarante", "tarifa_no_declarante", "tarifa_juridica",
                                                "activo"],
                   busqueda=["codigo", "nombre"], filtros=["impuesto", "activo"],
                   descripcion="Bases en UVT y tarifas editables: actualícelas cuando cambie la ley. "
                               "El valor de la UVT se fija por año en Contabilidad → Vigencias fiscales.")
cxps = Crud(CuentaPorPagar, columnas=["numero", "fecha", "tercero", "documento_soporte", "descripcion", "neto_pagar",
                                      ("saldo", "Saldo"), "vencimiento", "estado"],
            busqueda=["numero", "documento_soporte", "descripcion", "tercero__nombre", "tercero__documento"],
            filtros=["estado", "tipo"], crear=False, editar=False, eliminar=False, detalle="tesoreria:cxp",
            relacionados=["tercero"],
            acciones=[("Causar cuenta por pagar", "tesoreria:nueva_cxp", "plus-lg"),
                      ("Programación de pagos", "tesoreria:programacion", "calendar-week")])
egresos = Crud(Egreso, columnas=["numero", "fecha", "tercero", "cuenta_bancaria", "medio", "numero_cheque", "valor",
                                 "estado"],
               busqueda=["numero", "concepto", "tercero__nombre", "numero_cheque"], filtros=["estado", "medio",
                                                                                            "cuenta_bancaria"],
               crear=False, editar=False, eliminar=False, detalle="tesoreria:egreso", relacionados=["tercero"],
               acciones=[("Nuevo egreso", "tesoreria:nuevo_egreso", "plus-lg")])
recibos = Crud(ReciboCaja, columnas=["numero", "fecha", "tercero", "concepto", "cuenta_bancaria", "valor", "estado"],
               busqueda=["numero", "concepto", "tercero__nombre"], filtros=["estado"], crear=False, editar=False,
               eliminar=False, detalle="tesoreria:recibo", relacionados=["tercero"],
               acciones=[("Nuevo recibo de caja", "tesoreria:nuevo_recibo", "plus-lg")])
conciliaciones = Crud(Conciliacion, form_class=ConciliacionForm,
                      columnas=["cuenta_bancaria", "anio", "mes", "saldo_extracto", "estado"],
                      filtros=["cuenta_bancaria", "estado"], editar=False, detalle="tesoreria:conciliacion")

urlpatterns = [
    path("cxp/nueva/", views.nueva_cxp, name="nueva_cxp"),
    path("cxp/<int:pk>/", views.cxp, name="cxp"),
    path("egreso/nuevo/", views.nuevo_egreso, name="nuevo_egreso"),
    path("egreso/<int:pk>/", views.egreso, name="egreso"),
    path("recibo/nuevo/", views.nuevo_recibo, name="nuevo_recibo"),
    path("recibo/<int:pk>/", views.recibo, name="recibo"),
    path("conciliacion/<int:pk>/", views.conciliacion, name="conciliacion"),
    path("certificado/", views.certificado, name="certificado"),
    path("programacion/", views.programacion, name="programacion"),
] + bancos.urls(app_name) + retenciones.urls(app_name) + cxps.urls(app_name) + egresos.urls(app_name) + \
    recibos.urls(app_name) + conciliaciones.urls(app_name)
