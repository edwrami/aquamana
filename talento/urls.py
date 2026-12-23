from django.urls import path

from core.crud import Crud

from . import views
from .forms import AusenciaForm, ContratoForm, EvaluacionForm, EventoSSTForm
from .models import (Actividad, Ausencia, Cargo, Contrato, DocumentoEmpleado, EntregaDotacion, Estudio,
                     Evaluacion, EventoSST, ExamenMedico, Experiencia, Familiar, HojaVida, Participacion,
                     ProcesoDisciplinario)

app_name = "talento"
E = ["empleado__tercero__nombre", "empleado__tercero__documento"]
R = ["empleado__tercero"]

cruds = [
    Crud(Cargo, columnas=["codigo", "denominacion", "nivel", "grado", "dependencia", "plazas", "ocupadas", "vacantes",
                          "salario_asignado", "activo"],
         busqueda=["codigo", "denominacion"], filtros=["nivel", "dependencia", "activo"], relacionados=["dependencia"],
         detalle="talento:manual_funciones", eliminar=False,
         descripcion="Planta de personal y manual de funciones. Asigne a cada empleado su cargo en Nómina → Empleados."),
    Crud(HojaVida, columnas=["empleado", "fecha_nacimiento", "sexo", "grupo_sanguineo", "nivel_educativo",
                             "profesion", "celular"],
         busqueda=E + ["profesion"], filtros=["sexo", "nivel_educativo"], relacionados=R),
    Crud(Familiar, columnas=["empleado", "nombre", "parentesco", "fecha_nacimiento", "beneficiario_eps",
                             "beneficiario_caja", "dependiente_retencion"],
         busqueda=E + ["nombre"], filtros=["parentesco"], relacionados=R),
    Crud(Estudio, columnas=["empleado", "nivel", "titulo", "institucion", "fecha_grado", "graduado"],
         busqueda=E + ["titulo", "institucion"], filtros=["nivel", "graduado"], relacionados=R),
    Crud(Experiencia, columnas=["empleado", "entidad", "cargo", "fecha_inicio", "fecha_fin", "meses"],
         busqueda=E + ["entidad", "cargo"], relacionados=R),
    Crud(DocumentoEmpleado, columnas=["empleado", "tipo", "descripcion", "fecha_expedicion", "fecha_vencimiento",
                                      "archivo"],
         busqueda=E + ["descripcion"], filtros=["tipo"], relacionados=R),
    Crud(Contrato, form_class=ContratoForm,
         columnas=["numero", "empleado", "tipo", "cargo", "salario", "fecha_inicio", "fecha_fin", "dias_para_vencer",
                   "estado"],
         busqueda=E + ["numero"], filtros=["tipo", "estado"], relacionados=R + ["cargo"], eliminar=False),
    Crud(Ausencia, form_class=AusenciaForm,
         columnas=["empleado", "tipo", "fecha_inicio", "fecha_fin", "dias", "dias_habiles", "valor_entidad",
                   "estado"],
         busqueda=E, filtros=["tipo", "estado", "recobrado"], relacionados=R, detalle="talento:ausencia",
         descripcion="Registre la solicitud, apruébela y envíela a la nómina desde el detalle (botón del ojo)."),
    Crud(ExamenMedico, columnas=["empleado", "tipo", "fecha", "ips", "concepto", "proximo"],
         busqueda=E + ["ips"], filtros=["tipo", "concepto"], relacionados=R),
    Crud(EventoSST, form_class=EventoSSTForm,
         columnas=["empleado", "tipo", "gravedad", "fecha", "lugar", "dias_incapacidad", "fecha_reporte_arl",
                   "fecha_investigacion"],
         busqueda=E + ["lugar", "descripcion"], filtros=["tipo", "gravedad"], relacionados=R, eliminar=False),
    Crud(EntregaDotacion, columnas=["empleado", "tipo", "fecha", "elementos", "valor"],
         busqueda=E + ["elementos"], filtros=["tipo"], relacionados=R),
    Crud(Actividad, columnas=["tipo", "nombre", "fecha", "horas", "responsable", "costo", "estado"],
         busqueda=["nombre", "responsable"], filtros=["tipo", "estado"]),
    Crud(Participacion, columnas=["actividad", "empleado", "asistio", "calificacion"],
         busqueda=E + ["actividad__nombre"], filtros=["actividad", "asistio"], relacionados=R + ["actividad"]),
    Crud(Evaluacion, form_class=EvaluacionForm,
         columnas=["empleado", "tipo", "periodo", "fecha", "evaluador", "calificacion", "nivel"],
         busqueda=E + ["periodo", "evaluador"], filtros=["tipo"], relacionados=R),
    Crud(ProcesoDisciplinario, columnas=["numero", "empleado", "fecha_apertura", "tipo_falta", "estado", "sancion"],
         busqueda=E + ["numero", "hechos"], filtros=["tipo_falta", "estado", "sancion"], relacionados=R,
         eliminar=False),
]

urlpatterns = [
    path("", views.tablero, name="tablero"),
    path("empleado/<int:pk>/ficha/", views.ficha, name="ficha"),
    path("empleado/<int:pk>/certificado/", views.certificado, name="certificado"),
    path("vacaciones/", views.vacaciones, name="vacaciones"),
    path("planta/", views.planta, name="planta"),
    path("cargo/<int:pk>/manual/", views.manual_funciones, name="manual_funciones"),
    path("ausencia/<int:pk>/", views.ausencia, name="ausencia"),
    path("exportar/", views.exportar, name="exportar"),
]
for c in cruds:
    urlpatterns += c.urls(app_name)
