from collections import defaultdict
from decimal import Decimal

from django.db import transaction

from core.models import Consecutivo

from .models import Comprobante, CuentaContable, Movimiento
from .puc import CUENTAS, PUC_BASICO

PREFIJOS = {"FACTURACION": "CF", "RECAUDO": "CR", "FINANCIACION": "CA", "AJUSTE": "AJ",
            "EGRESO": "CE", "ANULACION": "AN"}


class DescuadreContable(Exception):
    pass


def cuenta(clave):
    codigo = CUENTAS.get(clave, clave)
    obj = CuentaContable.objects.filter(codigo=codigo).first()
    if obj:
        return obj
    nombre, naturaleza = next(((n, t) for c, n, t in PUC_BASICO if c == codigo), (f"Cuenta {codigo}", "D"))
    return CuentaContable.objects.create(codigo=codigo, nombre=nombre, naturaleza=naturaleza)


def registrar(tipo, descripcion, lineas, fecha=None, referencia="", usuario=None, tercero=""):
    """lineas: [(clave_o_codigo, debito, credito)] o con 4º elemento detalle. Agrupa por cuenta y valida partida doble."""
    agrupado = defaultdict(lambda: [Decimal("0"), Decimal("0"), ""])
    for linea in lineas:
        clave, debito, credito = linea[:3]
        agrupado[clave][0] += Decimal(debito or 0)
        agrupado[clave][1] += Decimal(credito or 0)
        if len(linea) > 3:
            agrupado[clave][2] = linea[3]
    total_d = sum(v[0] for v in agrupado.values())
    total_c = sum(v[1] for v in agrupado.values())
    if total_d != total_c:
        raise DescuadreContable(f"Comprobante descuadrado: débitos {total_d} ≠ créditos {total_c}")
    if total_d == 0:
        return None
    with transaction.atomic():
        kwargs = {"tipo": tipo, "descripcion": descripcion[:255], "referencia": referencia,
                  "creado_por": usuario if usuario and usuario.is_authenticated else None}
        if fecha:
            kwargs["fecha"] = fecha
        comp = Comprobante.objects.create(numero=Consecutivo.siguiente(f"COMP_{tipo}", PREFIJOS[tipo]), **kwargs)
        for clave, (d, c, detalle) in agrupado.items():
            neto_d, neto_c = (d - c, Decimal("0")) if d >= c else (Decimal("0"), c - d)
            if neto_d or neto_c:
                Movimiento.objects.create(comprobante=comp, cuenta=cuenta(clave), tercero=tercero[:200],
                                          detalle=detalle, debito=neto_d, credito=neto_c)
    return comp


def reversar(comprobante, descripcion, usuario=None, fecha=None):
    if comprobante is None:
        return None
    lineas = [(m.cuenta.codigo, m.credito, m.debito) for m in comprobante.movimientos.select_related("cuenta")]
    tercero = comprobante.movimientos.values_list("tercero", flat=True).first() or ""
    return registrar("ANULACION", descripcion, lineas, fecha=fecha, referencia=comprobante.numero,
                     usuario=usuario, tercero=tercero)
