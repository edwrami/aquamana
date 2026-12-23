from django.urls import path

from core.crud import Crud

from . import movil, portal, views
from .forms import NovedadForm, PerfilAdminForm, RutaRecoleccionForm, VehiculoForm
from .models import Comentario, Novedad, PerfilRecoleccion, RutaRecoleccion, Vehiculo

app_name = "recoleccion"
cruds = [
    Crud(Vehiculo, form_class=VehiculoForm, columnas=["placa", "marca", "modelo", "capacidad", "conductor", "activo"],
         busqueda=["placa", "marca", "conductor__first_name", "conductor__last_name"], filtros=["activo"],
         relacionados=["conductor"], eliminar=False,
         acciones=[("Mapa en vivo", "recoleccion:mapa", "geo-alt"), ("Historial", "recoleccion:historial", "clock-history")]),
    Crud(PerfilRecoleccion, form_class=PerfilAdminForm, titulo="Usuarios de recolección",
         columnas=["documento", ("usuario.get_full_name", "Nombre"), "tipo", "cargo", "barrio", "municipio", "telefono",
                   ("usuario.is_active", "Puede ingresar")],
         busqueda=["documento", "usuario__first_name", "usuario__last_name", "barrio"], filtros=["tipo", "cargo"],
         relacionados=["usuario"],
         descripcion="Ciudadanos (se registran solos en /recoleccion/), conductores y empleados de campo. "
                     "Los conductores y empleados los crea aquí el administrador con su contraseña."),
    Crud(Novedad, form_class=NovedadForm, columnas=["titulo", "fecha_creacion", "activo", "imagen"],
         busqueda=["titulo", "mensaje"], filtros=["activo"],
         descripcion="Al crear una novedad publicada, SIAA envía un aviso a todos los celulares suscritos."),
    Crud(RutaRecoleccion, form_class=RutaRecoleccionForm,
         columnas=["nombre", "residuo", "vehiculo", ("dias_texto", "Días"), "hora_inicio", "hora_fin", "activa"],
         busqueda=["nombre", "sectores", "barrios__nombre"], filtros=["residuo", "activa"], relacionados=["vehiculo"],
         descripcion="Lo que publique aquí lo ven los usuarios en la app (Horarios), con su barrio resaltado."),
    Crud(Comentario, columnas=[("usuario.get_full_name", "Ciudadano"), "calificacion", "mensaje", "fecha_creacion"],
         busqueda=["mensaje", "usuario__first_name", "usuario__last_name"], filtros=["calificacion"],
         relacionados=["usuario"], crear=False, editar=False),
]

# Rutas de la app pública (ciudadanos, conductores y empleados): solo en el servicio «solo recolección»
# (dirección pública del Recolector). Ver urls_app.py.
publico = [
    path("", views.inicio, name="inicio"),
    path("registro/", views.registro, name="registro"),
    path("ingresar/", views.ingresar, name="ingresar"),
    path("salir/", views.salir, name="salir"),
    path("entrar/<str:firma>/", views.entrar, name="entrar"),
    path("perfil/", views.perfil, name="perfil"),
    path("descargar-app/", views.descargar_app, name="descargar_app"),
    path("vehiculo/<int:vehiculo_id>/", views.conductor, name="conductor"),
    path("vehiculo/<int:vehiculo_id>/actualizar/", views.actualizar_vehiculo, name="actualizar_vehiculo"),
    path("empleado/", views.empleado, name="empleado"),
    path("empleado/actualizar/", views.actualizar_empleado, name="actualizar_empleado"),
    path("api/mi-historial/", views.api_mi_historial, name="api_mi_historial"),
    path("api/usuario-ubicacion/", views.api_ubicacion_ciudadano, name="api_ubicacion_ciudadano"),
    path("api/push-subscribe/", views.api_push_suscribir, name="api_push_suscribir"),
    path("api/push-unsubscribe/", views.api_push_cancelar, name="api_push_cancelar"),
    # portal del usuario: sus cuentas de servicios, horarios, PQRS, publicaciones y avisos
    path("mi-cuenta/", portal.mi_cuenta, name="mi_cuenta"),
    path("mi-cuenta/<int:pk>/", portal.cuenta, name="cuenta"),
    path("mi-cuenta/<int:pk>/desvincular/", portal.desvincular, name="desvincular"),
    path("mi-cuenta/factura/<int:pk>/", portal.factura, name="factura"),
    path("horarios/", portal.horarios, name="horarios"),
    path("pqrs/", portal.pqrs, name="pqrs"),
    path("pqrs/<int:pk>/", portal.pqr_detalle, name="pqr_detalle"),
    path("pqrs/<int:pk>/adjunto/", portal.pqr_adjunto, name="pqr_adjunto"),
    path("publicaciones/", portal.publicaciones, name="publicaciones"),
    path("avisos/", portal.bandeja, name="bandeja"),
    path("ayuda/", portal.ayuda, name="ayuda"),
    # app Android de conductores y empleados (ubicación con la app cerrada)
    path("api/movil/ingresar/", movil.ingresar, name="movil_ingresar"),
    path("api/movil/estado/", movil.estado, name="movil_estado"),
    path("api/movil/ubicaciones/", movil.ubicaciones, name="movil_ubicaciones"),
    path("api/movil/salir/", movil.salir, name="movil_salir"),
]

# Las usan los dos: el mapa del ciudadano y el mapa del administrador en SIAA
comunes = [
    path("mapa/", views.mapa, name="mapa"),
    path("api/historial/<int:vehiculo_id>/", views.api_historial, name="api_historial"),
    path("api/novedades/", views.api_novedades, name="api_novedades"),
    path("api/comentarios/", views.api_comentarios, name="api_comentarios"),
]

# Gestión: solo dentro de SIAA (administrador o el rol «Recolección (camiones y ciudadanos)»)
gestion = [
    path("api/historial/filtro/", views.api_historial_filtro, name="api_historial_filtro"),
    path("api/recorrido/<int:vehiculo_id>/<str:fecha>/", views.api_recorrido, name="api_recorrido"),
    path("api/recorrido-rango/", views.api_recorrido_rango, name="api_recorrido_rango"),
    path("api/exportar-excel/", views.api_exportar_excel, name="api_exportar_excel"),
    path("api/eliminar-ubicaciones/", views.api_eliminar_ubicaciones, name="api_eliminar_ubicaciones"),
    path("historial/", views.historial, name="historial"),
    path("empleados/mapa/", views.mapa_empleados, name="mapa_empleados"),
    path("empleados/api/historial/<int:perfil_id>/", views.api_emp_historial, name="api_emp_historial"),
    path("empleados/api/historial/filtro/", views.api_emp_filtro, name="api_emp_filtro"),
    path("empleados/api/recorrido/<int:perfil_id>/<str:fecha>/", views.api_emp_recorrido, name="api_emp_recorrido"),
    path("empleados/api/recorrido-rango/", views.api_emp_recorrido_rango, name="api_emp_recorrido_rango"),
    path("empleados/api/exportar-excel/", views.api_emp_exportar, name="api_emp_exportar"),
]
for c in cruds:
    gestion += c.urls(app_name)

urlpatterns = comunes + gestion
