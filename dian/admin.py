from django.contrib import admin

from .models import ConfiguracionDIAN, DocumentoElectronico, Numeracion

for m in (ConfiguracionDIAN, Numeracion, DocumentoElectronico):
    admin.site.register(m)
