from django.contrib import admin

from .models import AplicacionPago, Pago, PuntoRecaudo


class AplicacionInline(admin.TabularInline):
    model = AplicacionPago
    extra = 0
    readonly_fields = ("factura", "valor")


@admin.register(Pago)
class PagoAdmin(admin.ModelAdmin):
    list_display = ("numero", "fecha", "suscriptor", "valor", "medio", "estado")
    list_filter = ("estado", "medio", "punto")
    search_fields = ("numero", "suscriptor__codigo")
    inlines = [AplicacionInline]

    def has_add_permission(self, request):
        return False


admin.site.register(PuntoRecaudo)
