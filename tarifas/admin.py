from django.contrib import admin

from .models import Tarifa


@admin.register(Tarifa)
class TarifaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "uso", "estrato", "vigente_desde", "porcentaje", "activa")
    list_filter = ("uso", "activa")
