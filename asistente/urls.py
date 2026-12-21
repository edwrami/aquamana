from django.urls import path

from core.crud import Crud

from . import views
from .models import ConsultaIA

app_name = "asistente"
historial = Crud(ConsultaIA, columnas=["fecha", "usuario", "pregunta", "proveedor", "tokens_entrada", "tokens_salida",
                                       "error"],
                 busqueda=["pregunta", "respuesta", "usuario__username"], filtros=["proveedor"], crear=False,
                 editar=False, eliminar=False, relacionados=["usuario"])

urlpatterns = [path("", views.chat, name="chat"), path("preguntar/", views.preguntar, name="preguntar")] + \
    historial.urls(app_name)
