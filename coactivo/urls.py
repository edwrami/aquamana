from django.urls import path

from core.crud import Crud

from . import views
from .models import ObligacionEspecial, Proceso

app_name = "coactivo"
procesos = Crud(Proceso, columnas=["numero", "origen", "deudor", "documento", "capital", ("saldo", "Saldo"), "etapa",
                                   ("prescribe", "Prescribe"), "funcionario"],
                busqueda=["numero", "deudor", "documento", "titulo"], filtros=["etapa", "origen", "funcionario"],
                eliminar=False, detalle="coactivo:proceso", relacionados=["funcionario"],
                campos=["origen", "deudor", "documento", "direccion", "email", "suscriptor", "titulo", "fecha_titulo",
                        "capital", "intereses", "costas", "funcionario", "expediente", "observacion"],
                descripcion="Para abrir un proceso por deuda de servicios use el botón «Cobro» en la ficha del suscriptor.")
otras = Crud(ObligacionEspecial, columnas=["numero", "tipo", "tercero", "concepto", "valor", ("saldo", "Saldo"),
                                           "vencimiento", ("dias_mora", "Días mora"), "estado"],
             busqueda=["numero", "concepto", "tercero__nombre"], filtros=["tipo", "estado"], crear=False, editar=False,
             eliminar=False, detalle="coactivo:obligacion", relacionados=["tercero"],
             acciones=[("Nueva obligación", "coactivo:nueva_obligacion", "plus-lg")])

urlpatterns = [
    path("proceso/<int:pk>/", views.proceso, name="proceso"),
    path("proceso/<int:pk>/documento/<str:tipo>/", views.documento, name="documento"),
    path("suscriptor/<int:pk>/", views.desde_suscriptor, name="desde_suscriptor"),
    path("otras/nueva/", views.nueva_obligacion, name="nueva_obligacion"),
    path("otras/<int:pk>/", views.obligacion, name="obligacion"),
] + procesos.urls(app_name) + otras.urls(app_name)
