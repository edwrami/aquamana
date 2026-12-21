from django.contrib import admin

from .models import (Conciliacion, ConceptoRetencion, CuentaBancaria, CuentaPorPagar, Egreso, ReciboCaja,
                     RetencionPracticada)


@admin.register(ConceptoRetencion)
class ConceptoAdmin(admin.ModelAdmin):
    list_display = ["codigo", "nombre", "impuesto", "base_minima_uvt", "tarifa_declarante", "tarifa_no_declarante",
                    "activo"]
    list_editable = ["base_minima_uvt", "tarifa_declarante", "tarifa_no_declarante", "activo"]


@admin.register(CuentaPorPagar)
class CxPAdmin(admin.ModelAdmin):
    list_display = ["numero", "fecha", "tercero", "neto_pagar", "pagado", "estado"]
    list_filter = ["estado", "tipo"]
    search_fields = ["numero", "tercero__nombre", "documento_soporte"]
    readonly_fields = ["estado", "pagado", "neto_pagar", "total_retenciones"]


for m in (CuentaBancaria, Egreso, ReciboCaja, Conciliacion, RetencionPracticada):
    admin.site.register(m)
