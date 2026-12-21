from django.urls import path

from core.crud import Crud

from . import views
from .forms import PQRForm
from .models import PQR

app_name = "pqr"
pqrs = Crud(PQR, form_class=PQRForm,
            columnas=["radicado", "fecha_radicacion", "tipo", "causal", "nombre_solicitante", "fecha_vencimiento",
                      ("dias_restantes", "Días restantes"), "responsable", "estado"],
            busqueda=["radicado", "nombre_solicitante", "documento_solicitante", "suscriptor__codigo", "descripcion"],
            filtros=["estado", "tipo", "causal", "medio"], eliminar=False, detalle="pqr:detalle",
            relacionados=["responsable", "suscriptor"],
            descripcion="Peticiones, quejas, reclamos y recursos (Ley 142 de 1994). Plazo de respuesta en días hábiles.")

urlpatterns = [
    path("<int:pk>/", views.detalle, name="detalle"),
    path("<int:pk>/orden/", views.generar_orden, name="generar_orden"),
] + pqrs.urls(app_name)
