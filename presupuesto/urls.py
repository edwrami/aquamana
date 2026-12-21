from django.urls import path

from core.crud import Crud

from . import views
from .forms import ModificacionForm
from .models import CDP, EjecucionIngreso, Modificacion, RegistroPresupuestal, Rubro

app_name = "presupuesto"
rubros = Crud(Rubro, columnas=["anio", "codigo", "nombre", "tipo", "acepta_movimiento", "fuente",
                               "apropiacion_inicial", ("definitiva", "Definitiva"), ("saldo_disponible", "Disponible")],
              busqueda=["codigo", "nombre"], filtros=["anio", "tipo", "acepta_movimiento"],
              acciones=[("Importar presupuesto (CSV)", "presupuesto:importar", "upload"),
                        ("Ejecución de gastos", "presupuesto:ejecucion_gastos", "bar-chart"),
                        ("Ejecución de ingresos", "presupuesto:ejecucion_ingresos", "graph-up")],
              descripcion="Use la codificación del CCPET (Catálogo de Clasificación Presupuestal para Entidades "
                          "Territoriales y sus Descentralizadas) si la empresa es del orden territorial.")
modificaciones = Crud(Modificacion, form_class=ModificacionForm,
                      columnas=["numero", "anio", "fecha", "tipo", "acto_administrativo", "estado"],
                      busqueda=["numero", "acto_administrativo"], filtros=["anio", "tipo", "estado"],
                      editar=False, eliminar=False, detalle="presupuesto:modificacion")
cdps = Crud(CDP, columnas=["numero", "anio", "fecha", "objeto", "dependencia", ("valor", "Valor"), ("saldo", "Saldo"),
                           "estado"],
            busqueda=["numero", "objeto", "dependencia"], filtros=["anio", "estado"], crear=False, editar=False,
            eliminar=False, detalle="presupuesto:cdp", acciones=[("Expedir CDP", "presupuesto:nuevo_cdp", "plus-lg")])
rps = Crud(RegistroPresupuestal, columnas=["numero", "anio", "fecha", "cdp", "tercero", "contrato", ("valor", "Valor"),
                                           ("saldo", "Por obligar"), "estado"],
           busqueda=["numero", "objeto", "contrato", "tercero__nombre"], filtros=["anio", "estado"], crear=False,
           editar=False, eliminar=False, detalle="presupuesto:rp", relacionados=["cdp", "tercero"],
           descripcion="Para expedir un RP abra el CDP que lo respalda.")
ingresos = Crud(EjecucionIngreso, columnas=["fecha", "rubro", "tipo", "valor", "referencia"],
                busqueda=["rubro__codigo", "rubro__nombre", "referencia"], filtros=["tipo"], relacionados=["rubro"],
                acciones=[("Traer desde contabilidad", "presupuesto:consolidar", "arrow-repeat")])

urlpatterns = [
    path("cdp/nuevo/", views.nuevo_cdp, name="nuevo_cdp"),
    path("cdp/<int:pk>/", views.cdp, name="cdp"),
    path("cdp/<int:cdp_pk>/rp/", views.nuevo_rp, name="nuevo_rp"),
    path("rp/<int:pk>/", views.rp, name="rp"),
    path("modificacion/<int:pk>/", views.modificacion, name="modificacion"),
    path("ejecucion/gastos/", views.ejecucion, {"tipo": "gastos"}, name="ejecucion_gastos"),
    path("ejecucion/ingresos/", views.ejecucion, {"tipo": "ingresos"}, name="ejecucion_ingresos"),
    path("importar/", views.importar_rubros, name="importar"),
    path("consolidar/", views.consolidar, name="consolidar"),
    path("pac/", views.pac, name="pac"),
] + rubros.urls(app_name) + modificaciones.urls(app_name) + cdps.urls(app_name) + rps.urls(app_name) + \
    ingresos.urls(app_name)
