from django.contrib import admin

from .models import AcuerdoPago, CuotaAcuerdo


class CuotaInline(admin.TabularInline):
    model = CuotaAcuerdo
    extra = 0


@admin.register(AcuerdoPago)
class AcuerdoAdmin(admin.ModelAdmin):
    list_display = ("numero", "fecha", "suscriptor", "valor_financiado", "numero_cuotas", "estado")
    list_filter = ("estado",)
    inlines = [CuotaInline]
    raw_id_fields = ("suscriptor", "facturas")
