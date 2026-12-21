from django.urls import path

from core.crud import Crud

from . import views
from .models import AcuerdoPago

app_name = "cartera"
acuerdos = Crud(AcuerdoPago, columnas=["numero", "fecha", "suscriptor", "valor_financiado", "numero_cuotas",
                                       "valor_cuota", ("cuotas_facturadas", "Cuotas facturadas"), "estado"],
                busqueda=["numero", "suscriptor__codigo", "suscriptor__nombre"], filtros=["estado"],
                crear=False, editar=False, eliminar=False, detalle="cartera:acuerdo", relacionados=["suscriptor"],
                descripcion="Para crear un acuerdo, abra la ficha del suscriptor y use «Acuerdo de pago».")

urlpatterns = [
    path("acuerdo/nuevo/<int:suscriptor_pk>/", views.nuevo_acuerdo, name="nuevo_acuerdo"),
    path("acuerdo/<int:pk>/", views.acuerdo, name="acuerdo"),
    path("morosos/", views.lista_morosos, name="morosos"),
    path("edades/", views.edades, name="edades"),
] + acuerdos.urls(app_name)
