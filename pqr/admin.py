from django.contrib import admin

from .models import PQR


@admin.register(PQR)
class PQRAdmin(admin.ModelAdmin):
    list_display = ("radicado", "tipo", "nombre_solicitante", "fecha_radicacion", "fecha_vencimiento", "estado")
    list_filter = ("estado", "tipo", "causal")
    search_fields = ("radicado", "nombre_solicitante")
    raw_id_fields = ("suscriptor", "factura")
