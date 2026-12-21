from django.urls import path

from core.crud import Crud

from . import views
from .forms import TarifaForm
from .models import Tarifa

app_name = "tarifas"
tarifas = Crud(
    Tarifa, form_class=TarifaForm,
    columnas=["nombre", ("clase", "Clase"), "vigente_desde", "cf_acueducto", "m3_acueducto",
              "cf_alcantarillado", "m3_alcantarillado", ("porcentaje", "Subs./Contr. %"), "activa"],
    busqueda=["nombre"], filtros=["uso", "activa"],
    acciones=[("Simulador", "tarifas:simulador", "calculator")],
    descripcion="Tarifas por estrato y uso. Porcentaje negativo = subsidio; positivo = contribución.")

urlpatterns = [path("simulador/", views.simulador, name="simulador")] + tarifas.urls(app_name)
