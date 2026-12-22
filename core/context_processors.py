from django.db.utils import OperationalError, ProgrammingError


def empresa(request):
    from .models import Empresa
    try:
        from .inicial import configurado
        from .alcance import es_administrador
        return {"empresa": Empresa.get(), "siaa_configurado": configurado(),
                "es_admin": es_administrador(getattr(request, "user", None))}
    except (OperationalError, ProgrammingError):
        return {"empresa": None}
