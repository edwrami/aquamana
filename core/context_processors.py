from django.db.utils import OperationalError, ProgrammingError


def empresa(request):
    from .models import Empresa
    try:
        return {"empresa": Empresa.get()}
    except (OperationalError, ProgrammingError):
        return {"empresa": None}
