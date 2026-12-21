from django.urls import path

from . import organizacion, views

app_name = "core"
urlpatterns = [
    path("empresa/", views.empresa, name="empresa"),
    path("dependencias/", organizacion.dependencias, name="dependencias"),
    path("dependencias/nueva/", organizacion.dependencia, name="dependencia_nueva"),
    path("dependencias/<int:pk>/", organizacion.dependencia, name="dependencia"),
    path("usuarios/", organizacion.usuarios, name="usuarios"),
    path("usuarios/nuevo/", organizacion.usuario, name="usuario_nuevo"),
    path("usuarios/<int:pk>/", organizacion.usuario, name="usuario"),
    path("auditoria/", organizacion.auditoria, name="auditoria"),
]
