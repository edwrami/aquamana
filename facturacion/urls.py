from django.urls import path

from core.crud import Crud

from . import views, vistas_impresion
from .forms import CargoForm
from .models import CargoAdicional, Factura

app_name = "facturacion"
facturas = Crud(
    Factura, columnas=["numero", "periodo", "suscriptor.codigo", "suscriptor.nombre", "consumo_m3", "total_mes",
                       "saldo", "fecha_vencimiento", "estado"],
    busqueda=["numero", "suscriptor__codigo", "suscriptor__nombre"], filtros=["periodo", "estado"],
    crear=False, editar=False, eliminar=False, detalle="facturacion:detalle",
    relacionados=["suscriptor", "periodo"],
    acciones=[("Generar facturación", "facturacion:generar", "lightning-charge"),
              ("Exportar CSV", "facturacion:exportar", "filetype-csv")])
cargos = Crud(CargoAdicional, form_class=CargoForm,
              columnas=["fecha", "suscriptor", "concepto", "valor", "factura", "orden"],
              busqueda=["suscriptor__codigo", "suscriptor__nombre", "concepto"], relacionados=["suscriptor", "factura"],
              descripcion="Cobros adicionales que se incluyen automáticamente en la siguiente factura.")

urlpatterns = [
    path("factura/<int:pk>/", views.detalle, name="detalle"),
    path("factura/<int:pk>/preimpreso/", vistas_impresion.una, name="imprimir_una"),
    path("impresion/", vistas_impresion.lote, name="imprimir_lote"),
    path("impresion/formato/", vistas_impresion.formato, name="formato_nuevo"),
    path("impresion/formato/<int:pk>/", vistas_impresion.formato, name="formato"),
    path("impresion/formato/<int:pk>/calibracion/", vistas_impresion.calibracion, name="calibracion"),
    path("factura/<int:pk>/anular/", views.anular, name="anular"),
    path("generar/", views.generar, name="generar"),
    path("generar/suscriptor/<int:suscriptor_pk>/", views.generar_individual, name="generar_individual"),
    path("exportar/", views.exportar, name="exportar"),
    path("resumen/<int:pk>/", views.resumen_periodo, name="resumen"),
] + facturas.urls(app_name) + cargos.urls(app_name)
