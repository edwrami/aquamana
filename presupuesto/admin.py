from django.contrib import admin

from .models import CDP, EjecucionIngreso, Modificacion, RegistroPresupuestal, Rubro


@admin.register(Rubro)
class RubroAdmin(admin.ModelAdmin):
    list_display = ["anio", "codigo", "nombre", "tipo", "acepta_movimiento", "apropiacion_inicial"]
    list_filter = ["anio", "tipo"]
    search_fields = ["codigo", "nombre"]


for m in (CDP, RegistroPresupuestal, Modificacion, EjecucionIngreso):
    admin.site.register(m)
