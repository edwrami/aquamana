"""Alcance de información por usuario: el administrador limita a cada funcionario a ciertas rutas, puntos de
recaudo, bodegas o dependencias. Vacío = sin restricción. Se aplica a listados, fichas, el asistente y los
respaldos personales."""
from django.db.models import Q

ROL_ADMINISTRADOR = "Gerente / Administrador"


def es_administrador(usuario):
    """El administrador (superusuario o rol «Gerente / Administrador») ve todas las dependencias y toda la información."""
    if not usuario or not usuario.is_authenticated:
        return False
    if usuario.is_superuser:
        return True
    if not hasattr(usuario, "_siaa_es_admin"):
        usuario._siaa_es_admin = usuario.groups.filter(name=ROL_ADMINISTRADOR).exists()
    return usuario._siaa_es_admin

# modelo -> [(ruta del filtro, tipo de alcance)]
REGLAS = {
    "suscriptores.suscriptor": [("ruta", "rutas")],
    "suscriptores.medidor": [("suscriptor__ruta", "rutas")],
    "lecturas.lectura": [("suscriptor__ruta", "rutas")],
    "facturacion.factura": [("suscriptor__ruta", "rutas")],
    "facturacion.cargoadicional": [("suscriptor__ruta", "rutas")],
    "cartera.acuerdopago": [("suscriptor__ruta", "rutas")],
    "pqr.pqr": [("suscriptor__ruta", "rutas")],
    "operaciones.ordentrabajo": [("suscriptor__ruta", "rutas")],
    "recaudo.pago": [("punto", "puntos")],
    "recaudo.puntorecaudo": [("pk", "puntos")],
    "suscriptores.ruta": [("pk", "rutas")],
    "almacen.documentoalmacen": [("bodega", "bodegas")],
    "almacen.existencia": [("bodega", "bodegas")],
    "almacen.tomafisica": [("bodega", "bodegas")],
    "almacen.bodega": [("pk", "bodegas")],
    "documental.radicado": [("dependencia", "dependencias")],
    "documental.expediente": [("dependencia", "dependencias")],
    "contratacion.contrato": [("dependencia", "dependencias")],
    "nomina.empleado": [("dependencia", "dependencias")],
    "talento.hojavida": [("empleado__dependencia", "dependencias")],
    "talento.familiar": [("empleado__dependencia", "dependencias")],
    "talento.estudio": [("empleado__dependencia", "dependencias")],
    "talento.experiencia": [("empleado__dependencia", "dependencias")],
    "talento.documentoempleado": [("empleado__dependencia", "dependencias")],
    "talento.contrato": [("empleado__dependencia", "dependencias")],
    "talento.ausencia": [("empleado__dependencia", "dependencias")],
    "talento.examenmedico": [("empleado__dependencia", "dependencias")],
    "talento.eventosst": [("empleado__dependencia", "dependencias")],
    "talento.entregadotacion": [("empleado__dependencia", "dependencias")],
    "talento.participacion": [("empleado__dependencia", "dependencias")],
    "talento.evaluacion": [("empleado__dependencia", "dependencias")],
    "talento.procesodisciplinario": [("empleado__dependencia", "dependencias")],
    "talento.cargo": [("dependencia", "dependencias")],
}
NULOS_PERMITIDOS = {"suscriptor__ruta"}  # órdenes y PQR sin suscriptor siguen visibles


def limites(usuario):
    if not usuario or not usuario.is_authenticated or es_administrador(usuario):
        return {}
    perfil = getattr(usuario, "perfil", None)
    if not perfil:
        return {}
    res = {}
    for tipo in ("rutas", "puntos", "bodegas", "dependencias"):
        ids = list(getattr(perfil, tipo).values_list("pk", flat=True))
        if ids:
            res[tipo] = ids
    return res


def aplicar(qs, usuario):
    reglas = REGLAS.get(qs.model._meta.label_lower)
    if not reglas:
        return qs
    lim = limites(usuario)
    for ruta, tipo in reglas:
        if tipo in lim:
            cond = Q(**{f"{ruta}__in": lim[tipo]})
            if ruta in NULOS_PERMITIDOS:
                cond |= Q(**{f"{ruta}__isnull": True})
            qs = qs.filter(cond)
    return qs
