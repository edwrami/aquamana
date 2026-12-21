from django.contrib import admin

from .models import Actuacion, ObligacionEspecial, Proceso

for m in (Proceso, Actuacion, ObligacionEspecial):
    admin.site.register(m)
