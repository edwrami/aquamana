from django.contrib import admin

from .models import Consecutivo, Empresa

admin.site.register(Empresa)


@admin.register(Consecutivo)
class ConsecutivoAdmin(admin.ModelAdmin):
    list_display = ("clave", "valor")
