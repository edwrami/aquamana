from django.urls import path

from . import views

app_name = "migracion"
urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("<int:pk>/", views.mapear, name="mapear"),
    path("lote/<int:pk>/", views.lote, name="lote"),
    path("<int:pk>/errores/", views.errores, name="errores"),
    path("plantilla/<str:entidad>/", views.plantilla, name="plantilla"),
]
