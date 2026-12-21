from django.urls import path

from . import api

urlpatterns = [
    path("suscriptores/", api.suscriptores, name="api_suscriptores"),
    path("lecturas/", api.lecturas, name="api_lecturas"),
]
