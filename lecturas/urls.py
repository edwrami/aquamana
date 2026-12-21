from django.urls import path

from core.crud import Crud

from . import views
from .forms import LecturaForm, PeriodoForm
from .models import Lectura, Periodo

app_name = "lecturas"
periodos = Crud(
    Periodo, form_class=PeriodoForm,
    columnas=[("__str__", "Periodo"), "fecha_inicio", "fecha_fin", "fecha_emision", "fecha_vencimiento",
              "fecha_suspension", "estado"],
    filtros=["estado", "anio"], eliminar=False,
    acciones_post=[("Siguiente periodo", "lecturas:nuevo_periodo", "calendar-plus")],
    descripcion="Use el botón «Siguiente periodo» para crear el próximo mes con fechas automáticas.")
lecturas = Crud(
    Lectura, form_class=LecturaForm,
    columnas=["periodo", "suscriptor.codigo", "suscriptor.nombre", "lectura_anterior", "lectura_actual",
              "consumo", "promedio", "consumo_facturado", "novedad", "requiere_critica"],
    busqueda=["suscriptor__codigo", "suscriptor__nombre"],
    filtros=["periodo", "novedad", "tipo_consumo", "requiere_critica"],
    relacionados=["suscriptor", "periodo"],
    acciones=[("Digitar por ruta", "lecturas:digitar", "grid-3x3"),
              ("Crítica", "lecturas:critica", "exclamation-triangle")])

urlpatterns = [
    path("digitar/", views.digitar, name="digitar"),
    path("critica/", views.critica, name="critica"),
    path("critica/<int:pk>/", views.revisar, name="revisar"),
    path("periodo/siguiente/", views.nuevo_periodo, name="nuevo_periodo"),
] + periodos.urls(app_name) + lecturas.urls(app_name)
