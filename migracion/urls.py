from django.urls import path

from . import views

app_name = "migracion"
urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("<int:pk>/", views.mapear, name="mapear"),
    path("<int:pk>/errores/", views.errores, name="errores"),
    path("plantilla/<str:entidad>/", views.plantilla, name="plantilla"),
]
