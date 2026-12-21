from django.contrib import admin

from .models import Material, MovimientoInventario, OrdenTrabajo


@admin.register(OrdenTrabajo)
class OrdenAdmin(admin.ModelAdmin):
    list_display = ("numero", "tipo", "suscriptor", "estado", "tecnico", "fecha_creacion")
    list_filter = ("estado", "tipo")
    search_fields = ("numero", "suscriptor__codigo")
    raw_id_fields = ("suscriptor", "pqr", "medidor_instalado")


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre", "unidad", "stock", "stock_minimo", "costo_unitario")
    readonly_fields = ("stock",)


@admin.register(MovimientoInventario)
class MovimientoAdmin(admin.ModelAdmin):
    list_display = ("fecha", "material", "tipo", "cantidad", "orden")
    list_filter = ("tipo",)
