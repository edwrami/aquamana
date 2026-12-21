from django.urls import path

from core.crud import Crud

from . import views
from .forms import MovimientoForm, OrdenForm
from .models import Material, MovimientoInventario, OrdenTrabajo

app_name = "operaciones"
ordenes = Crud(OrdenTrabajo, form_class=OrdenForm,
               columnas=["numero", "fecha_creacion", "tipo", "prioridad", "suscriptor", "direccion", "tecnico",
                         "fecha_programada", "estado"],
               busqueda=["numero", "suscriptor__codigo", "suscriptor__nombre", "direccion", "descripcion"],
               filtros=["estado", "tipo", "prioridad", "tecnico"], eliminar=False, detalle="operaciones:detalle",
               relacionados=["suscriptor", "tecnico"])
materiales = Crud(Material, columnas=["codigo", "nombre", "unidad", "stock", "stock_minimo", "costo_unitario",
                                      ("bajo_minimo", "Bajo mínimo")],
                  busqueda=["codigo", "nombre"], filtros=["unidad"],
                  acciones=[("Movimientos", "operaciones:movimientoinventario_lista", "arrow-left-right")])
movimientos = Crud(MovimientoInventario, form_class=MovimientoForm,
                   columnas=["fecha", "material", "tipo", "cantidad", "costo_unitario", "orden", "documento"],
                   busqueda=["material__nombre", "material__codigo", "documento"], filtros=["tipo", "material"],
                   editar=False, eliminar=False, relacionados=["material", "orden"])

urlpatterns = [
    path("orden/<int:pk>/", views.detalle, name="detalle"),
    path("orden/<int:pk>/ejecutar/", views.ejecutar, name="ejecutar"),
] + ordenes.urls(app_name) + materiales.urls(app_name) + movimientos.urls(app_name)
