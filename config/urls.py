from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from core import respaldos
from core.ayuda import ayuda
from core.ayuda import pantalla as ayuda_pantalla
from core.licencia import pagina as licencia
from core.respaldo_usuario import automatico as respaldo_automatico
from core.respaldo_usuario import mi_respaldo
from core.inicial import actualizar, configuracion_inicial, reiniciar
from core.views import archivo
from reportes.views import dashboard

admin.site.site_header = "SIAA - Administración"
admin.site.site_title = "SIAA"
admin.site.index_title = "Administración del sistema"

urlpatterns = [
    path("", dashboard, name="inicio"),
    path("ingresar/", auth_views.LoginView.as_view(), name="login"),
    path("salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("admin/", admin.site.urls),
    path("configuracion/", include("core.urls")),
    path("suscriptores/", include("suscriptores.urls")),
    path("tarifas/", include("tarifas.urls")),
    path("lecturas/", include("lecturas.urls")),
    path("facturacion/", include("facturacion.urls")),
    path("recaudo/", include("recaudo.urls")),
    path("cartera/", include("cartera.urls")),
    path("pqr/", include("pqr.urls")),
    path("operaciones/", include("operaciones.urls")),
    path("contabilidad/", include("contabilidad.urls")),
    path("almacen/", include("almacen.urls")),
    path("tesoreria/", include("tesoreria.urls")),
    path("presupuesto/", include("presupuesto.urls")),
    path("sincronizacion/", include("sincronizacion.urls")),
    path("aseo/", include("aseo.urls")),
    path("documental/", include("documental.urls")),
    path("nomina/", include("nomina.urls")),
    path("talento/", include("talento.urls")),
    path("recoleccion/", include("recoleccion.urls")),
    path("coactivo/", include("coactivo.urls")),
    path("tributos/", include("tributos.urls")),
    path("planeacion/", include("planeacion.urls")),
    path("asistente/", include("asistente.urls")),
    path("dian/", include("dian.urls")),
    path("contratacion/", include("contratacion.urls")),
    path("migracion/", include("migracion.urls")),
    path("reportes/", include("reportes.urls")),
    path("api/", include("lecturas.api_urls")),
    path("archivos/<path:ruta>", archivo, name="archivo"),
    path("ayuda/", ayuda, name="ayuda"),
    path("ayuda/pantalla/", ayuda_pantalla, name="ayuda_pantalla"),
    path("licencia/", licencia, name="licencia"),
    path("sistema/respaldos/", respaldos.panel, name="respaldos"),
    path("sistema/respaldos/cargar/", respaldos.restaurar, name="respaldo_restaurar"),
    path("sistema/respaldos/<int:pk>/<str:desde>/", respaldos.descargar, name="respaldo_descargar"),
    path("respaldo/", mi_respaldo, name="mi_respaldo"),
    path("respaldo/automatico/", respaldo_automatico, name="respaldo_automatico"),
    path("configuracion-inicial/", configuracion_inicial, name="configuracion_inicial"),
    path("sistema/actualizar/", actualizar, name="actualizar"),
    path("sistema/reiniciar/", reiniciar, name="reiniciar"),
    path("ayuda/<str:capitulo>/", ayuda, name="ayuda_capitulo"),
]
