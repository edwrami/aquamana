from django.urls import path

from core.crud import Crud

from . import views
from .models import Contrato, ItemPAA

app_name = "contratacion"
contratos = Crud(Contrato, columnas=["numero", "tipo", "contratista", "objeto", "valor", ("valor_total", "Valor total"),
                                     "fecha_terminacion", ("avance_financiero", "% pagado"), "estado"],
                 busqueda=["numero", "objeto", "contratista__nombre", "contratista__documento", "numero_proceso"],
                 filtros=["anio", "estado", "tipo", "modalidad"], eliminar=False, detalle="contratacion:contrato",
                 relacionados=["contratista"], acciones=[("Exportar para SIA Observa / SIRECI", "contratacion:exportar",
                                                          "download")])
paa = Crud(ItemPAA, columnas=["anio", "codigo_unspsc", "descripcion", "fecha_estimada", "modalidad", "valor", "dependencia"],
           busqueda=["descripcion", "codigo_unspsc"], filtros=["anio", "modalidad"], relacionados=["dependencia"])

urlpatterns = [path("contrato/<int:pk>/", views.contrato, name="contrato"),
               path("exportar/", views.exportar, name="exportar")] + contratos.urls(app_name) + paa.urls(app_name)
