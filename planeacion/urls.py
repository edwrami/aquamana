from django.urls import path

from core.crud import Crud

from . import views
from .models import AvanceMeta, Componente, Meta, Plan, Proyecto

app_name = "planeacion"
planes = Crud(Plan, columnas=["tipo", "nombre", "anio_inicio", "anio_fin", "acto", "vigente"],
              detalle="planeacion:seguimiento", filtros=["tipo", "vigente"])
componentes = Crud(Componente, columnas=["plan", "nivel", "codigo", "nombre", "padre"], filtros=["plan", "nivel"],
                   busqueda=["codigo", "nombre"], relacionados=["plan", "padre"])
metas = Crud(Meta, columnas=["componente", "codigo", "tipo", "indicador", "linea_base", "meta", ("ejecutado", "Ejecutado"),
                             ("avance_pct", "% avance"), "dependencia"],
             filtros=["tipo", "dependencia"], busqueda=["codigo", "indicador", "descripcion"],
             relacionados=["componente", "dependencia"])
avances = Crud(AvanceMeta, columnas=["meta", "anio", "programado", "ejecutado"], filtros=["anio"],
               relacionados=["meta"])
proyectos = Crud(Proyecto, columnas=["codigo", "nombre", "dependencia", "valor_total", ("apropiado", "Apropiado"),
                                     ("comprometido", "Comprometido"), "avance_fisico", "estado"],
                 filtros=["estado", "dependencia"], busqueda=["codigo", "nombre"], relacionados=["dependencia"])

urlpatterns = [path("plan/<int:pk>/seguimiento/", views.seguimiento, name="seguimiento")] + planes.urls(app_name) + \
    componentes.urls(app_name) + metas.urls(app_name) + avances.urls(app_name) + proyectos.urls(app_name)
