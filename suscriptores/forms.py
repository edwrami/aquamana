from core.forms import BaseModelForm

from .models import Suscriptor


class SuscriptorForm(BaseModelForm):
    class Meta:
        model = Suscriptor
        exclude = ["saldo_favor"]
