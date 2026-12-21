from django.urls import path

from core.crud import Crud

from . import views
from .models import CentroCosto, Comprobante, CuentaContable, CuentaParametro, Tercero, VigenciaFiscal

app_name = "contabilidad"
cuentas = Crud(CuentaContable, columnas=["codigo", "nombre", "naturaleza", "acepta_movimiento", "requiere_tercero",
                                         "activa"],
               busqueda=["codigo", "nombre"], filtros=["naturaleza", "acepta_movimiento", "activa"],
               detalle="contabilidad:auxiliar",
               acciones=[("Cargar / importar catálogo", "contabilidad:catalogo", "upload"),
                         ("Cuentas parametrizadas", "contabilidad:cuentaparametro_lista", "sliders"),
                         ("Balance de prueba", "contabilidad:balance", "journal-text")])
comprobantes = Crud(Comprobante, columnas=["numero", "tipo", "fecha", "descripcion", "referencia"],
                    busqueda=["numero", "descripcion", "referencia"], filtros=["tipo"],
                    crear=False, editar=False, eliminar=False, detalle="contabilidad:comprobante",
                    acciones=[("Nota de contabilidad", "contabilidad:nota", "plus-lg"),
                              ("Libro diario", "contabilidad:diario", "book")],
                    descripcion="Facturación, recaudo, almacén, tesorería y depreciación generan sus comprobantes "
                                "automáticamente. Los ajustes manuales se registran como nota de contabilidad.")
terceros = Crud(Tercero, columnas=["tipo_documento", ("documento_completo", "Documento"), "nombre", "tipo_persona",
                                   "responsable_iva", "declarante_renta", "autorretenedor", "es_proveedor",
                                   "es_empleado", "activo"],
                busqueda=["documento", "nombre", "email"], filtros=["tipo_persona", "es_proveedor", "es_empleado",
                                                                   "activo"], eliminar=False)
vigencias = Crud(VigenciaFiscal, columnas=["anio", "uvt", "smmlv", "norma_uvt"],
                 descripcion="Actualice la UVT cada año (la DIAN la fija por resolución en noviembre/diciembre).")
parametros = Crud(CuentaParametro, columnas=["clave", "descripcion", "cuenta"], busqueda=["clave", "descripcion",
                                                                                        "cuenta__codigo"],
                  eliminar=False, relacionados=["cuenta"],
                  descripcion="Cuenta que usa cada proceso automático. Cámbiela si su catálogo usa otra subcuenta.")

centros = Crud(CentroCosto, columnas=["codigo", "nombre", "sede", "servicio", "activo"], busqueda=["codigo", "nombre"],
               filtros=["servicio", "activo"])

urlpatterns = [
    path("comprobante/<int:pk>/", views.comprobante, name="comprobante"),
    path("balance/", views.balance, name="balance"),
    path("auxiliar/<int:pk>/", views.auxiliar, name="auxiliar"),
    path("nota/", views.nota, name="nota"),
    path("periodos/", views.periodos, name="periodos"),
    path("catalogo/", views.catalogo, name="catalogo"),
    path("diario/", views.libro_diario, name="diario"),
    path("mayor/", views.libro_mayor, name="mayor"),
    path("estado/situacion/", views.estados, {"tipo": "situacion"}, name="situacion"),
    path("estado/resultados/", views.estados, {"tipo": "resultados"}, name="resultados"),
    path("auxiliar-tercero/", views.auxiliar_tercero, name="auxiliar_tercero"),
] + cuentas.urls(app_name) + comprobantes.urls(app_name) + terceros.urls(app_name) + vigencias.urls(app_name) + \
    parametros.urls(app_name) + centros.urls(app_name)
