from django.contrib import admin

from .models import Aforo, PrestadorAseo, TarifaAseo

admin.site.register(PrestadorAseo)
admin.site.register(TarifaAseo)
admin.site.register(Aforo)
