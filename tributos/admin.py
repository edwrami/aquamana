from django.contrib import admin

from .models import Establecimiento, Liquidacion, ParametrosTributarios, Predio, TarifaPredial

for m in (Predio, Establecimiento, TarifaPredial, ParametrosTributarios, Liquidacion):
    admin.site.register(m)
