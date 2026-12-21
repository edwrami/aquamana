from django.urls import path

from . import views

app_name = "sincronizacion"
urlpatterns = [path("", views.panel, name="panel")]
