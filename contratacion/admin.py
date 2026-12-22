from django.contrib import admin

from .models import Acta, Contrato, Garantia, ItemPAA

for m in (Contrato, Garantia, Acta, ItemPAA):
    admin.site.register(m)
