from django.contrib import admin

from .models import CargoAdicional, DetalleFactura, Factura


class DetalleInline(admin.TabularInline):
    model = DetalleFactura
    extra = 0
    can_delete = False
    readonly_fields = ("tipo", "concepto", "cantidad", "valor_unitario", "valor")


@admin.register(Factura)
class FacturaAdmin(admin.ModelAdmin):
    list_display = ("numero", "periodo", "suscriptor", "total_mes", "saldo", "estado")
    list_filter = ("estado", "periodo")
    search_fields = ("numero", "suscriptor__codigo", "suscriptor__nombre")
    inlines = [DetalleInline]
    readonly_fields = [f.name for f in Factura._meta.fields]

    def has_add_permission(self, request):
        return False


@admin.register(CargoAdicional)
class CargoAdmin(admin.ModelAdmin):
    list_display = ("fecha", "suscriptor", "concepto", "valor", "factura")
    raw_id_fields = ("suscriptor", "orden")
