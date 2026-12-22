from django.db.utils import OperationalError, ProgrammingError


def empresa(request):
    from .models import Empresa
    try:
        from .inicial import configurado
        return {"empresa": Empresa.get(), "siaa_configurado": configurado()}
    except (OperationalError, ProgrammingError):
        return {"empresa": None}
