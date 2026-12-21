from collections import defaultdict
from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum

from core.models import Consecutivo

from .models import Comprobante, CuentaContable, CuentaParametro, Movimiento, PeriodoContable
from .puc import CUENTAS, PUC_BASICO

PREFIJOS = {"NOMINA": "NM", "FACTURACION": "CF", "RECAUDO": "CR", "FINANCIACION": "CA", "AJUSTE": "AJ",
            "EGRESO": "CE", "ANULACION": "AN", "CAUSACION": "CC", "INGRESO": "RC", "ALMACEN": "AL",
            "DEPRECIACION": "DP", "DIARIO": "ND", "APERTURA": "SI", "CIERRE": "CI"}
CERO = Decimal("0")


class DescuadreContable(Exception):
    pass


class PeriodoCerrado(Exception):
    pass


def _marco():
    from core.models import Empresa
    try:
        return Empresa.get().marco_contable
    except Exception:
        return "CGN_EMPRESAS"


def cuenta(clave):
    """Devuelve la CuentaContable para una clave de proceso (CAJA, CXC...) o un código directo.

    Orden: parametrización del administrador → catálogo del marco contable → plan básico anterior.
    """
    from .catalogos import CLAVES, codigo_clave, cuentas_de

    if isinstance(clave, CuentaContable):
        return clave
    param = CuentaParametro.objects.select_related("cuenta").filter(clave=clave).first()
    if param:
        return param.cuenta
    marco = _marco()
    if clave in CLAVES:
        codigo = codigo_clave(clave, marco)
    else:
        codigo = CUENTAS.get(clave, clave)
    obj = CuentaContable.objects.filter(codigo=codigo).first()
    if obj:
        return obj
    catalogo = cuentas_de(marco) + PUC_BASICO
    nombre, naturaleza = next(((n, t) for c, n, t in catalogo if c == codigo), (f"Cuenta {codigo}", "D"))
    return CuentaContable.objects.create(codigo=codigo, nombre=nombre, naturaleza=naturaleza)


def validar_periodo(fecha):
    if PeriodoContable.esta_cerrado(fecha):
        raise PeriodoCerrado(f"El periodo contable {fecha:%Y-%m} está cerrado. Ábralo o use otra fecha.")


def registrar(tipo, descripcion, lineas, fecha=None, referencia="", usuario=None, tercero="", tercero_ref=None):
    """Registra un comprobante en partida doble.

    lineas: [(clave_o_codigo_o_cuenta, debito, credito[, detalle[, base]])]. Agrupa por cuenta y valida
    que débitos = créditos. tercero_ref: objeto Tercero (NIT) para auxiliares y certificados.
    """
    from django.utils import timezone

    fecha = fecha or timezone.localdate()
    validar_periodo(fecha)
    agrupado = defaultdict(lambda: [CERO, CERO, "", CERO])
    for linea in lineas:
        clave, debito, credito = linea[:3]
        cc = linea[5] if len(linea) > 5 else None
        k = (clave.pk if isinstance(clave, CuentaContable) else clave, cc.pk if cc else None)
        agrupado[k][0] += Decimal(debito or 0)
        agrupado[k][1] += Decimal(credito or 0)
        if len(linea) > 3 and linea[3]:
            agrupado[k][2] = linea[3]
        if len(linea) > 4 and linea[4]:
            agrupado[k][3] += Decimal(linea[4])
    total_d = sum(v[0] for v in agrupado.values())
    total_c = sum(v[1] for v in agrupado.values())
    if total_d != total_c:
        raise DescuadreContable(f"Comprobante descuadrado: débitos {total_d} ≠ créditos {total_c}")
    if total_d == 0:
        return None
    if tercero_ref and not tercero:
        tercero = tercero_ref.nombre
    with transaction.atomic():
        comp = Comprobante.objects.create(
            tipo=tipo, numero=Consecutivo.siguiente(f"COMP_{tipo}", PREFIJOS[tipo]), fecha=fecha,
            descripcion=descripcion[:255], referencia=referencia[:60],
            creado_por=usuario if usuario and usuario.is_authenticated else None)
        for (k, cc), (d, c, detalle, base) in agrupado.items():
            cta = CuentaContable.objects.get(pk=k) if isinstance(k, int) else cuenta(k)
            neto_d, neto_c = (d - c, CERO) if d >= c else (CERO, c - d)
            if neto_d or neto_c:
                Movimiento.objects.create(comprobante=comp, cuenta=cta, tercero=(tercero or "")[:200],
                                          tercero_ref=tercero_ref, detalle=detalle[:200], debito=neto_d,
                                          credito=neto_c, base=base, centro_costo_id=cc)
    return comp


def reversar(comprobante, descripcion, usuario=None, fecha=None):
    if comprobante is None:
        return None
    movs = list(comprobante.movimientos.select_related("cuenta", "tercero_ref", "centro_costo"))
    lineas = [(m.cuenta, m.credito, m.debito, m.detalle, m.base, m.centro_costo) for m in movs]
    tercero = movs[0].tercero if movs else ""
    tercero_ref = movs[0].tercero_ref if movs else None
    return registrar("ANULACION", descripcion, lineas, fecha=fecha, referencia=comprobante.numero,
                     usuario=usuario, tercero=tercero, tercero_ref=tercero_ref)


# ---------------------------------------------------------------------------------------------- saldos
def saldos(hasta=None, desde=None, prefijo=None):
    """{codigo: (debitos, creditos)} de las cuentas con movimiento en el rango."""
    qs = Movimiento.objects.all()
    if desde:
        qs = qs.filter(comprobante__fecha__gte=desde)
    if hasta:
        qs = qs.filter(comprobante__fecha__lte=hasta)
    if prefijo:
        qs = qs.filter(cuenta__codigo__startswith=prefijo)
    return {f["cuenta__codigo"]: (f["d"] or CERO, f["c"] or CERO)
            for f in qs.values("cuenta__codigo").annotate(d=Sum("debito"), c=Sum("credito"))}


def saldo_cuenta(codigo_prefijo, hasta=None, desde=None, naturaleza=None):
    qs = Movimiento.objects.filter(cuenta__codigo__startswith=codigo_prefijo)
    if desde:
        qs = qs.filter(comprobante__fecha__gte=desde)
    if hasta:
        qs = qs.filter(comprobante__fecha__lte=hasta)
    t = qs.aggregate(d=Sum("debito"), c=Sum("credito"))
    d, c = t["d"] or CERO, t["c"] or CERO
    if naturaleza is None:
        naturaleza = "D" if codigo_prefijo[:1] in "15679" else "C"
    return d - c if naturaleza == "D" else c - d


def estado_financiero(clases, hasta, desde=None, nivel_codigo=4):
    """Agrupa saldos por cuenta al nivel indicado (largo del código) para las clases dadas."""
    nombres = dict(CuentaContable.objects.values_list("codigo", "nombre"))
    grupos = defaultdict(lambda: CERO)
    for codigo, (d, c) in saldos(hasta=hasta, desde=desde).items():
        if codigo[:1] not in clases:
            continue
        nat = "D" if codigo[:1] in "15679" else "C"
        valor = d - c if nat == "D" else c - d
        grupos[codigo[:nivel_codigo]] += valor
    filas = []
    for clase in clases:
        cuentas_clase = sorted(k for k in grupos if k.startswith(clase))
        total = sum((grupos[k] for k in cuentas_clase), CERO)
        filas.append({"codigo": clase, "nombre": nombres.get(clase, f"Clase {clase}"), "valor": total,
                      "nivel": 1})
        for k in cuentas_clase:
            if grupos[k]:
                filas.append({"codigo": k, "nombre": nombres.get(k, k), "valor": grupos[k], "nivel": 2})
    return filas


@transaction.atomic
def cerrar_ejercicio(anio, usuario=None):
    """Cancela las cuentas de resultado (4, 5, 6, 7) contra el resultado del ejercicio al 31 de diciembre."""
    import datetime

    fecha = datetime.date(anio, 12, 31)
    if Comprobante.objects.filter(tipo="CIERRE", fecha=fecha).exists():
        raise ValueError(f"El ejercicio {anio} ya fue cerrado.")
    lineas, utilidad = [], CERO
    movs = (Movimiento.objects.filter(comprobante__fecha__year=anio)
            .filter(Q(cuenta__codigo__startswith="4") | Q(cuenta__codigo__startswith="5")
                    | Q(cuenta__codigo__startswith="6") | Q(cuenta__codigo__startswith="7"))
            .values("cuenta_id").annotate(d=Sum("debito"), c=Sum("credito")))
    for f in movs:
        neto = (f["d"] or CERO) - (f["c"] or CERO)
        if neto > 0:
            lineas.append((CuentaContable.objects.get(pk=f["cuenta_id"]), CERO, neto, "Cierre"))
        elif neto < 0:
            lineas.append((CuentaContable.objects.get(pk=f["cuenta_id"]), -neto, CERO, "Cierre"))
        utilidad -= neto
    if not lineas:
        return None
    if utilidad >= 0:
        lineas.append(("RESULTADO_EJERCICIO", CERO, utilidad, "Utilidad del ejercicio"))
    else:
        lineas.append(("RESULTADO_EJERCICIO", -utilidad, CERO, "Pérdida del ejercicio"))
    return registrar("CIERRE", f"Cierre del ejercicio {anio}", lineas, fecha=fecha, usuario=usuario)
