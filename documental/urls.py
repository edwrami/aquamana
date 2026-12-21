from django.urls import path

from core.crud import Crud

from . import views
from .models import Expediente, Prestamo, RetencionDocumental, Serie, Subserie, TipoTramite, Transferencia

app_name = "documental"
series = Crud(Serie, columnas=["codigo", "nombre"], busqueda=["codigo", "nombre"],
              acciones=[("Subseries", "documental:subserie_lista", "diagram-2"),
                        ("Tablas de retención", "documental:trd", "table")])
subseries = Crud(Subserie, columnas=["serie", "codigo", "nombre"], busqueda=["codigo", "nombre", "serie__nombre"],
                 filtros=["serie"], relacionados=["serie"])
trds = Crud(RetencionDocumental, columnas=["dependencia", "subserie", "anios_gestion", "anios_central", "disposicion",
                                           "soporte"],
            filtros=["dependencia", "disposicion"], relacionados=["dependencia", "subserie__serie"],
            acciones=[("Ver TRD por dependencia", "documental:trd", "printer")])
tramites = Crud(TipoTramite, columnas=["nombre", "dias_habiles", "requiere_respuesta", "norma"])
expedientes = Crud(Expediente, columnas=["codigo", "nombre", "dependencia", "subserie", "anio", "estado", "caja",
                                         "carpeta"],
                   busqueda=["codigo", "nombre", "tercero", "palabras_clave", "suscriptor__codigo"],
                   filtros=["estado", "dependencia", "anio"], eliminar=False, detalle="documental:expediente",
                   relacionados=["dependencia", "subserie__serie"],
                   campos=["nombre", "dependencia", "subserie", "anio", "fecha_apertura", "soporte", "caja", "carpeta",
                           "ubicacion", "tercero", "suscriptor", "palabras_clave", "observacion"])
prestamos = Crud(Prestamo, columnas=["expediente", "solicitante", "fecha", "devolver_el", "devuelto_el", "estado"],
                 filtros=["estado"], crear=False, relacionados=["expediente", "solicitante"])
transferencias = Crud(Transferencia, columnas=["tipo", "dependencia", "fecha", "estado", "acta"],
                      filtros=["tipo", "estado", "dependencia"], detalle="documental:transferencia",
                      campos=["tipo", "dependencia", "fecha", "acta", "observacion"])

urlpatterns = [
    path("radicar/", views.radicar, name="radicar"),
    path("bandeja/", views.bandeja, name="bandeja"),
    path("radicado/<int:pk>/", views.radicado, name="radicado"),
    path("radicado/<int:pk>/rotulo/", views.rotulo, name="rotulo"),
    path("expediente/<int:pk>/", views.expediente, name="expediente"),
    path("trd/", views.trd, name="trd"),
    path("transferencia/<int:pk>/", views.transferencia, name="transferencia"),
] + series.urls(app_name) + subseries.urls(app_name) + trds.urls(app_name) + tramites.urls(app_name) + \
    expedientes.urls(app_name) + prestamos.urls(app_name) + transferencias.urls(app_name)
