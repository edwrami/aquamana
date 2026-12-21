from django.contrib import admin

from .models import AvanceMeta, Componente, Meta, Plan, Proyecto

for m in (Plan, Componente, Meta, AvanceMeta, Proyecto):
    admin.site.register(m)
