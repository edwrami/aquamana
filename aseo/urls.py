from django.urls import path

from core.crud import Crud

from . import views
from .models import Aforo, PrestadorAseo, TarifaAseo

app_name = "aseo"
prestadores = Crud(PrestadorAseo, columnas=["nombre", "propio", "tercero", "convenio", "comision_pct", "activo"])
tarifas = Crud(TarifaAseo, columnas=["nombre", "prestador", "uso", "estrato", "vigente_desde", ("cft", "CFT"),
                                     ("cvna", "CVNA $/t"), "trna", "porcentaje", "activa"],
               filtros=["uso", "estrato", "activa", "prestador"], relacionados=["prestador"],
               descripcion="Registre los costos de referencia aprobados en el estudio tarifario (Res. CRA 720/2015 "
                           "o 853/2018). Tarifa = [CFT + CVNA×(TRBL+TRLU+TRNA+TRRA) + VBA×TA] × (1 ± factor).",
               acciones=[("Informe de aseo", "aseo:informe", "bar-chart")])
aforos = Crud(Aforo, columnas=["suscriptor", "tipo", "fecha", "toneladas_mes", "unidades", "acta", "vigente"],
              busqueda=["suscriptor__codigo", "suscriptor__nombre", "acta"], filtros=["tipo", "vigente"],
              relacionados=["suscriptor"])

urlpatterns = [path("informe/", views.informe, name="informe")] + prestadores.urls(app_name) + \
    tarifas.urls(app_name) + aforos.urls(app_name)
