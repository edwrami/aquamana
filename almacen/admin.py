from django.contrib import admin

from .models import (Activo, Bodega, Depreciacion, DocumentoAlmacen, Existencia, GrupoActivo, ItemDocumento,
                     MovimientoActivo, TomaFisica)


class ItemInline(admin.TabularInline):
    model = ItemDocumento
    extra = 0


@admin.register(DocumentoAlmacen)
class DocumentoAdmin(admin.ModelAdmin):
    list_display = ["numero", "tipo", "fecha", "bodega", "tercero", "estado"]
    list_filter = ["tipo", "estado", "bodega"]
    search_fields = ["numero", "factura_proveedor"]
    inlines = [ItemInline]
    readonly_fields = ["estado"]


@admin.register(Activo)
class ActivoAdmin(admin.ModelAdmin):
    list_display = ["placa", "nombre", "grupo", "dependencia", "costo", "depreciacion_acumulada", "estado"]
    list_filter = ["estado", "grupo"]
    search_fields = ["placa", "nombre", "serial"]


for m in (Bodega, Existencia, GrupoActivo, MovimientoActivo, TomaFisica, Depreciacion):
    admin.site.register(m)
