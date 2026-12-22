from django.urls import path

from core.crud import Crud

from . import views
from .models import DocumentoElectronico, Numeracion

app_name = "dian"
numeraciones = Crud(Numeracion, columnas=["tipo", "prefijo", "resolucion", "desde", "hasta", "actual",
                                          ("disponibles", "Disponibles"), "vigente_hasta", "activa"],
                    filtros=["tipo", "activa"],
                    descripcion="Rangos autorizados por la DIAN para cada tipo de documento electrónico.")
documentos = Crud(DocumentoElectronico, columnas=["fecha", "tipo", "numero", "factura", "estado", "cufe", "intentos"],
                  busqueda=["numero", "cufe", "factura__numero", "factura__suscriptor__codigo"],
                  filtros=["tipo", "estado"], crear=False, editar=False, eliminar=False, detalle="dian:documento",
                  relacionados=["factura"],
                  acciones=[("Configuración", "dian:configuracion", "gear"),
                            ("Numeraciones", "dian:numeracion_lista", "123")],
                  descripcion="Se envían solos cuando hay internet. Los pendientes o con error se reintentan.")

urlpatterns = [path("configuracion/", views.configuracion, name="configuracion"),
               path("documento/<int:pk>/", views.documento, name="documento")] + \
    numeraciones.urls(app_name) + documentos.urls(app_name)
