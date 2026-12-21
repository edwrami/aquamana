from django.contrib import admin

from .models import Barrio, Medidor, Ruta, Suscriptor


class MedidorInline(admin.TabularInline):
    model = Medidor
    extra = 0


@admin.register(Suscriptor)
class SuscriptorAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre", "direccion", "uso", "estrato", "ruta", "estado")
    list_filter = ("estado", "uso", "estrato", "ruta")
    search_fields = ("codigo", "nombre", "numero_documento", "direccion")
    inlines = [MedidorInline]


@admin.register(Medidor)
class MedidorAdmin(admin.ModelAdmin):
    list_display = ("serial", "marca", "suscriptor", "estado")
    list_filter = ("estado",)
    search_fields = ("serial",)


admin.site.register(Barrio)
admin.site.register(Ruta)
