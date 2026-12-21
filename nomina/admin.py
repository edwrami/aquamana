from django.contrib import admin

from .models import ConceptoNomina, Empleado, Liquidacion, Novedad, PeriodoNomina

for m in (Empleado, ConceptoNomina, PeriodoNomina, Novedad, Liquidacion):
    admin.site.register(m)
