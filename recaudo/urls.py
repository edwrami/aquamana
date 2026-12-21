from django.urls import path

from core.crud import Crud

from . import views
from .models import Pago, PuntoRecaudo

app_name = "recaudo"
pagos = Crud(Pago, columnas=["numero", "fecha", "suscriptor.codigo", "suscriptor.nombre", "valor", "medio", "punto",
                             "estado"],
             busqueda=["numero", "suscriptor__codigo", "suscriptor__nombre", "referencia"],
             filtros=["estado", "medio", "punto"], crear=False, editar=False, eliminar=False,
             detalle="recaudo:recibo", relacionados=["suscriptor", "punto"],
             acciones=[("Registrar pago", "recaudo:registrar", "cash-coin"),
                       ("Cuadre de caja", "recaudo:cuadre", "calculator")])
puntos = Crud(PuntoRecaudo, columnas=["nombre", "tipo", "numero_cuenta", "activo"], filtros=["tipo", "activo"])

urlpatterns = [
    path("registrar/", views.registrar, name="registrar"),
    path("recibo/<int:pk>/", views.recibo, name="recibo"),
    path("recibo/<int:pk>/anular/", views.anular, name="anular"),
    path("cuadre/", views.cuadre_caja, name="cuadre"),
] + pagos.urls(app_name) + puntos.urls(app_name)
