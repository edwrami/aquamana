from django.urls import path

from core.crud import Crud

from . import views
from .models import Comprobante, CuentaContable

app_name = "contabilidad"
cuentas = Crud(CuentaContable, columnas=["codigo", "nombre", "naturaleza", "activa"],
               busqueda=["codigo", "nombre"], filtros=["naturaleza", "activa"], detalle="contabilidad:auxiliar",
               acciones=[("Balance de prueba", "contabilidad:balance", "journal-text")])
comprobantes = Crud(Comprobante, columnas=["numero", "tipo", "fecha", "descripcion", "referencia"],
                    busqueda=["numero", "descripcion", "referencia"], filtros=["tipo"],
                    crear=False, editar=False, eliminar=False, detalle="contabilidad:comprobante",
                    descripcion="Los comprobantes se generan automáticamente. Los manuales se registran "
                                "desde el panel de administración.")

urlpatterns = [
    path("comprobante/<int:pk>/", views.comprobante, name="comprobante"),
    path("balance/", views.balance, name="balance"),
    path("auxiliar/<int:pk>/", views.auxiliar, name="auxiliar"),
] + cuentas.urls(app_name) + comprobantes.urls(app_name)
