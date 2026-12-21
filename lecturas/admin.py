from django.contrib import admin

from .models import Lectura, Periodo


@admin.register(Periodo)
class PeriodoAdmin(admin.ModelAdmin):
    list_display = ("__str__", "fecha_emision", "fecha_vencimiento", "estado")


@admin.register(Lectura)
class LecturaAdmin(admin.ModelAdmin):
    list_display = ("periodo", "suscriptor", "lectura_anterior", "lectura_actual", "consumo_facturado",
                    "novedad", "requiere_critica")
    list_filter = ("periodo", "novedad", "requiere_critica")
    search_fields = ("suscriptor__codigo", "suscriptor__nombre")
    raw_id_fields = ("suscriptor", "medidor")
