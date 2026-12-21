from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("empresa/", views.empresa, name="empresa"),
]
