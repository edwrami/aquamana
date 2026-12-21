from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet

from core.models import Consecutivo

from .models import Comprobante, CuentaContable, Movimiento


class MovimientoFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        d = c = 0
        for f in self.forms:
            if f.cleaned_data and not f.cleaned_data.get("DELETE"):
                d += f.cleaned_data.get("debito") or 0
                c += f.cleaned_data.get("credito") or 0
        if d != c:
            raise ValidationError(f"El comprobante no cuadra: débitos {d} ≠ créditos {c}.")


class MovimientoInline(admin.TabularInline):
    model = Movimiento
    formset = MovimientoFormSet
    extra = 2
    autocomplete_fields = ["cuenta"]


@admin.register(Comprobante)
class ComprobanteAdmin(admin.ModelAdmin):
    list_display = ("numero", "tipo", "fecha", "descripcion")
    list_filter = ("tipo",)
    search_fields = ("numero", "descripcion")
    inlines = [MovimientoInline]
    readonly_fields = ("numero",)

    def save_model(self, request, obj, form, change):
        if not obj.numero:
            from .services import PREFIJOS
            obj.numero = Consecutivo.siguiente(f"COMP_{obj.tipo}", PREFIJOS[obj.tipo])
            obj.creado_por = request.user
        super().save_model(request, obj, form, change)


@admin.register(CuentaContable)
class CuentaAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre", "naturaleza", "activa")
    search_fields = ("codigo", "nombre")


from .models import CuentaParametro, PeriodoContable, Tercero, VigenciaFiscal  # noqa: E402


@admin.register(Tercero)
class TerceroAdmin(admin.ModelAdmin):
    list_display = ["documento", "dv", "nombre", "tipo_persona", "responsable_iva", "declarante_renta", "activo"]
    search_fields = ["documento", "nombre"]
    list_filter = ["tipo_persona", "es_proveedor", "es_empleado"]


@admin.register(CuentaParametro)
class CuentaParametroAdmin(admin.ModelAdmin):
    list_display = ["clave", "descripcion", "cuenta"]
    autocomplete_fields = ["cuenta"]


admin.site.register(VigenciaFiscal)
admin.site.register(PeriodoContable)
