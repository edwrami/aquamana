from django.urls import path

from core.crud import Crud

from . import views
from .forms import SuscriptorForm
from .models import Barrio, Medidor, Ruta, Suscriptor

app_name = "suscriptores"

suscriptores = Crud(
    Suscriptor, form_class=SuscriptorForm,
    columnas=["codigo", "nombre", "numero_documento", "direccion", "barrio", ("clase_uso", "Clase de uso"),
              "ruta.codigo", "estado"],
    busqueda=["codigo", "nombre", "numero_documento", "direccion"],
    filtros=["estado", "uso", "estrato", "ruta", "barrio"],
    detalle="suscriptores:detalle", relacionados=["barrio", "ruta"],
    descripcion="Catastro de usuarios de los servicios de acueducto y alcantarillado.")
medidores = Crud(
    Medidor, columnas=["serial", "marca", "tipo", "diametro", "suscriptor", "fecha_instalacion", "estado"],
    busqueda=["serial", "marca", "suscriptor__nombre", "suscriptor__codigo"], filtros=["estado", "tipo"],
    relacionados=["suscriptor"])
barrios = Crud(Barrio, columnas=["nombre", "sector", "zona"], busqueda=["nombre", "sector"], filtros=["zona"])
rutas = Crud(Ruta, columnas=["codigo", "nombre", "ciclo", "lector"], busqueda=["codigo", "nombre"])

urlpatterns = [
    path("suscriptor/<int:pk>/", views.detalle, name="detalle"),
] + suscriptores.urls(app_name) + medidores.urls(app_name) + barrios.urls(app_name) + rutas.urls(app_name)
