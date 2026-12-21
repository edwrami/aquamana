from django.urls import path

from . import entes, gerencia, views

app_name = "reportes"
urlpatterns = [
    path("consumos/", views.consumos, name="consumos"),
    path("recaudo/", views.recaudo, name="recaudo"),
    path("facturacion/", views.facturacion, name="facturacion"),
    path("indicadores/", views.indicadores, name="indicadores"),
    path("gerencia/", gerencia.gerencia, name="gerencia"),
    path("entes/", entes.entes, name="entes"),
]
