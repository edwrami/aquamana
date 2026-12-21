from django.urls import path

from core.crud import Crud

from . import views
from .models import Establecimiento, Liquidacion, ParametrosTributarios, Predio, TarifaPredial

app_name = "tributos"
predios = Crud(Predio, columnas=["codigo_catastral", "direccion", "propietario", "destino", "avaluo", "anio_avaluo",
                                 "exento", "activo"],
               busqueda=["codigo_catastral", "matricula", "direccion", "propietario__nombre", "propietario__documento"],
               filtros=["destino", "exento", "activo"], eliminar=False, relacionados=["propietario"],
               acciones=[("Liquidar predial", "tributos:liquidar_predial", "calculator")])
establecimientos = Crud(Establecimiento, columnas=["nombre", "contribuyente", "actividad", "tarifa_por_mil", "avisos",
                                                   "activo"],
                        busqueda=["nombre", "matricula", "contribuyente__nombre", "contribuyente__documento"],
                        filtros=["activo"], eliminar=False, relacionados=["contribuyente"],
                        acciones=[("Registrar declaración ICA", "tributos:declarar_ica", "file-earmark-text")])
tarifas = Crud(TarifaPredial, columnas=["anio", "destino", "estrato", "avaluo_desde", "avaluo_hasta", "tarifa_por_mil"],
               filtros=["anio", "destino"])
parametros = Crud(ParametrosTributarios, columnas=["anio", "sobretasa_ambiental_por_mil", "sobretasa_bomberil_pct",
                                                   "descuento_pronto_pago_pct", "fecha_vencimiento_predial",
                                                   "fecha_vencimiento_ica", "tasa_mora_anual"])
liquidaciones = Crud(Liquidacion, columnas=["numero", "tipo", "anio", "tercero", "base", "total", ("saldo", "Saldo"),
                                            "vencimiento", "estado"],
                     busqueda=["numero", "tercero__nombre", "tercero__documento", "predio__codigo_catastral"],
                     filtros=["tipo", "anio", "estado"], crear=False, editar=False, eliminar=False,
                     detalle="tributos:liquidacion", relacionados=["tercero"])

urlpatterns = [
    path("predial/liquidar/", views.liquidar_predial, name="liquidar_predial"),
    path("ica/declarar/", views.declarar_ica, name="declarar_ica"),
    path("liquidacion/<int:pk>/", views.liquidacion, name="liquidacion"),
] + predios.urls(app_name) + establecimientos.urls(app_name) + tarifas.urls(app_name) + \
    parametros.urls(app_name) + liquidaciones.urls(app_name)
