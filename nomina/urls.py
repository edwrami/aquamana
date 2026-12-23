from django.urls import path

from core.crud import Crud

from . import views
from .models import ConceptoNomina, Empleado, Novedad, PeriodoNomina

app_name = "nomina"
empleados = Crud(Empleado, columnas=["tercero", "cargo", "dependencia", "area", "tipo_contrato", "salario",
                                     "fecha_ingreso", "activo"],
                 busqueda=["tercero__nombre", "tercero__documento", "cargo"], filtros=["area", "tipo_contrato", "activo"],
                 eliminar=False, relacionados=["tercero", "dependencia"], detalle="talento:ficha",
                 descripcion="Primero cree el empleado como tercero (Contabilidad → Terceros) marcándolo como empleado.")
conceptos = Crud(ConceptoNomina, columnas=["codigo", "nombre", "tipo", "salarial", "factor", "cuenta_debito",
                                           "cuenta_credito", "activo"],
                 busqueda=["codigo", "nombre"], filtros=["tipo", "activo"], eliminar=False,
                 descripcion="Porcentajes y factores editables (aportes, horas extras, recargos). Las cuentas vacías "
                             "usan la parametrización contable.")
periodos = Crud(PeriodoNomina, columnas=["anio", "mes", "periodicidad", "quincena", "fecha_pago", "liquidar_prima",
                                         "liquidar_cesantias", "estado"],
                eliminar=False, detalle="nomina:periodo")
novedades = Crud(Novedad, columnas=["periodo", "empleado", "concepto", "cantidad", "valor", "dias_no_laborados",
                                    "observacion"],
                 filtros=["periodo", "concepto"], relacionados=["periodo", "empleado__tercero", "concepto"])

urlpatterns = [
    path("periodo/<int:pk>/", views.periodo, name="periodo"),
    path("desprendible/<int:pk>/", views.desprendible, name="desprendible"),
    path("exportar/<int:pk>/", views.exportar, name="exportar"),
    path("retiro/", views.retiro, name="retiro"),
    path("retiro/<int:pk>/", views.acta_retiro, name="acta_retiro"),
] + empleados.urls(app_name) + conceptos.urls(app_name) + periodos.urls(app_name) + novedades.urls(app_name)
