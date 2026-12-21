from django.contrib import admin

from .models import (Documento, Expediente, Prestamo, Radicado, RetencionDocumental, Serie, Subserie, TipoTramite,
                     Transferencia)

for m in (Serie, Subserie, RetencionDocumental, TipoTramite, Expediente, Documento, Radicado, Prestamo, Transferencia):
    admin.site.register(m)
