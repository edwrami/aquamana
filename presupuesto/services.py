"""Reglas del presupuesto público: no se compromete sin disponibilidad, no se obliga sin compromiso,
no se paga sin obligación, y no se supera la apropiación definitiva."""
import calendar
import datetime
from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum

from core.models import Consecutivo, Empresa

from .models import (CDP, EjecucionIngreso, LineaCDP, LineaModificacion, LineaRP, Modificacion, Obligacion,
                     PagoPresupuestal, RegistroPresupuestal, Rubro)

CERO = Decimal("0")


class ErrorPresupuestal(Exception):
    pass


def activo():
    try:
        return Empresa.get().maneja_presupuesto
    except Exception:
        return False


def _num(tipo, anio):
    return Consecutivo.siguiente(f"PPTO_{tipo}_{anio}", f"{tipo}{anio}", ancho=5)


# ------------------------------------------------------------------------------ modificaciones
@transaction.atomic
def aprobar_modificacion(mod):
    if mod.estado != "BORRADOR":
        raise ErrorPresupuestal("Solo se aprueban modificaciones en borrador.")
    lineas = list(mod.lineas.select_related("rubro"))
    if not lineas:
        raise ErrorPresupuestal("La modificación no tiene rubros.")
    for l in lineas:
        if l.rubro.anio != mod.anio or not l.rubro.acepta_movimiento:
            raise ErrorPresupuestal(f"El rubro {l.rubro} no es de detalle de la vigencia {mod.anio}.")
    ing_c = sum((l.credito for l in lineas if l.rubro.tipo == "INGRESO"), CERO)
    gas_c = sum((l.credito for l in lineas if l.rubro.tipo == "GASTO"), CERO)
    ing_r = sum((l.contracredito for l in lineas if l.rubro.tipo == "INGRESO"), CERO)
    gas_r = sum((l.contracredito for l in lineas if l.rubro.tipo == "GASTO"), CERO)
    if mod.tipo == "ADICION" and (ing_c != gas_c or ing_c == 0 or ing_r or gas_r):
        raise ErrorPresupuestal("En una adición los créditos de ingresos y de gastos deben ser iguales.")
    if mod.tipo == "REDUCCION" and (ing_r != gas_r or ing_r == 0 or ing_c or gas_c):
        raise ErrorPresupuestal("En una reducción los contracréditos de ingresos y de gastos deben ser iguales.")
    if mod.tipo == "TRASLADO" and (gas_c != gas_r or gas_c == 0 or ing_c or ing_r):
        raise ErrorPresupuestal("En un traslado solo hay rubros de gasto y créditos = contracréditos.")
    for l in lineas:
        if l.contracredito and l.rubro.tipo == "GASTO" and l.contracredito > l.rubro.saldo_disponible:
            raise ErrorPresupuestal(f"El rubro {l.rubro} solo tiene {l.rubro.saldo_disponible} sin comprometer.")
    mod.numero = _num("MOD", mod.anio)
    mod.estado = "APROBADA"
    mod.save()
    return mod


# ------------------------------------------------------------------------------ CDP
@transaction.atomic
def expedir_cdp(anio, objeto, lineas, usuario=None, fecha=None, dependencia="", solicitante=""):
    """lineas: [(rubro, valor)]"""
    if not lineas:
        raise ErrorPresupuestal("El CDP debe afectar al menos un rubro.")
    for rubro, valor in lineas:
        rubro = Rubro.objects.select_for_update().get(pk=rubro.pk)
        if rubro.tipo != "GASTO" or not rubro.acepta_movimiento or rubro.anio != anio:
            raise ErrorPresupuestal(f"{rubro} no es un rubro de gasto de detalle de la vigencia {anio}.")
        if valor <= 0:
            raise ErrorPresupuestal("Los valores deben ser positivos.")
        if valor > rubro.saldo_disponible:
            raise ErrorPresupuestal(f"Saldo insuficiente en {rubro}: disponible {rubro.saldo_disponible}.")
    cdp = CDP.objects.create(anio=anio, numero=_num("CDP", anio), fecha=fecha or datetime.date.today(),
                             objeto=objeto, dependencia=dependencia, solicitante=solicitante, expidio=usuario)
    for rubro, valor in lineas:
        LineaCDP.objects.create(cdp=cdp, rubro=rubro, valor=valor)
    return cdp


@transaction.atomic
def liberar_cdp(cdp):
    """Libera el saldo no comprometido. Si no tiene compromisos, lo anula."""
    if not cdp.registros.filter(estado="VIGENTE").exists():
        cdp.estado = "ANULADO"
        cdp.save(update_fields=["estado"])
        return
    for l in cdp.lineas.all():
        saldo = l.saldo
        if saldo > 0:
            l.liberado += saldo
            l.save(update_fields=["liberado"])


# ------------------------------------------------------------------------------ RP
@transaction.atomic
def registrar_rp(cdp, tercero, objeto, lineas, contrato="", usuario=None, fecha=None):
    if cdp.estado != "VIGENTE":
        raise ErrorPresupuestal("El CDP está anulado.")
    if not lineas:
        raise ErrorPresupuestal("El registro debe afectar al menos un rubro.")
    for rubro, valor in lineas:
        linea_cdp = cdp.lineas.filter(rubro=rubro).first()
        if not linea_cdp:
            raise ErrorPresupuestal(f"El rubro {rubro} no está en el CDP {cdp.numero}.")
        if valor <= 0 or valor > linea_cdp.saldo:
            raise ErrorPresupuestal(f"El valor para {rubro} supera el saldo del CDP ({linea_cdp.saldo}).")
    rp = RegistroPresupuestal.objects.create(anio=cdp.anio, numero=_num("RP", cdp.anio), cdp=cdp, tercero=tercero,
                                             objeto=objeto, contrato=contrato, expidio=usuario,
                                             fecha=fecha or datetime.date.today())
    for rubro, valor in lineas:
        LineaRP.objects.create(rp=rp, rubro=rubro, valor=valor)
    return rp


@transaction.atomic
def liberar_rp(rp):
    """Libera el saldo no obligado (terminación o liquidación del contrato)."""
    if not rp.obligaciones.filter(anulada=False).exists():
        rp.estado = "ANULADO"
        rp.save(update_fields=["estado"])
        return
    for l in rp.lineas.all():
        obligado = Obligacion.objects.filter(rp=rp, rubro=l.rubro, anulada=False).aggregate(t=Sum("valor"))["t"] or CERO
        saldo = l.valor - l.liberado - obligado
        if saldo > 0:
            l.liberado += saldo
            l.save(update_fields=["liberado"])


# ------------------------------------------------------------------------------ obligación y pago
def obligar(cxp, rp, valor, rubro=None):
    """Crea la obligación presupuestal de una cuenta por pagar contra el RP."""
    if rp.estado != "VIGENTE":
        raise ErrorPresupuestal("El registro presupuestal está anulado.")
    if rp.tercero_id != cxp.tercero_id:
        raise ErrorPresupuestal("El tercero de la cuenta por pagar no coincide con el del registro presupuestal.")
    lineas = list(rp.lineas.select_related("rubro"))
    if rubro is None:
        if len(lineas) != 1:
            raise ErrorPresupuestal("El RP tiene varios rubros: indique el rubro de la cuenta por pagar.")
        rubro = lineas[0].rubro
    linea = next((l for l in lineas if l.rubro_id == rubro.pk), None)
    if not linea:
        raise ErrorPresupuestal(f"El rubro {rubro} no está en el RP {rp.numero}.")
    obligado = Obligacion.objects.filter(rp=rp, rubro=rubro, anulada=False).aggregate(t=Sum("valor"))["t"] or CERO
    saldo = linea.valor - linea.liberado - obligado
    if valor > saldo:
        raise ErrorPresupuestal(f"La obligación ({valor}) supera el saldo del RP en {rubro} ({saldo}).")
    return Obligacion.objects.create(rp=rp, rubro=rubro, cuenta_por_pagar=cxp, valor=valor, fecha=cxp.fecha)


def pagar(egreso, cxp, valor_neto_pagado):
    """Registra el pago presupuestal proporcional (el pago presupuestal es por el valor bruto)."""
    for ob in cxp.obligaciones.filter(anulada=False):
        if not cxp.neto_pagar:
            continue
        valor = (ob.valor * valor_neto_pagado / cxp.neto_pagar).quantize(Decimal("0.01"))
        if cxp.saldo <= 0:  # último pago: completa el valor exacto
            pagado = ob.pagos.filter(anulado=False).aggregate(t=Sum("valor"))["t"] or CERO
            valor = ob.valor - pagado
        if valor > 0:
            PagoPresupuestal.objects.create(obligacion=ob, egreso=egreso, valor=valor, fecha=egreso.fecha)


# ------------------------------------------------------------------------------ ingresos
@transaction.atomic
def consolidar_ingresos(anio, mes):
    """Trae a los rubros de ingreso el reconocimiento (facturación) y el recaudo del mes desde la contabilidad,
    según los prefijos de cuentas configurados en cada rubro (clase 4 → reconocimiento; clase 1 → recaudo)."""
    from contabilidad.models import Movimiento

    ref = f"AUTO-{anio}-{mes:02d}"
    EjecucionIngreso.objects.filter(referencia=ref).delete()
    fecha = datetime.date(anio, mes, calendar.monthrange(anio, mes)[1])
    creados = 0
    for rubro in Rubro.objects.filter(anio=anio, tipo="INGRESO", acepta_movimiento=True).exclude(cuentas_contables=""):
        prefijos = [p.strip() for p in rubro.cuentas_contables.split(",") if p.strip()]
        base = Movimiento.objects.filter(comprobante__fecha__year=anio, comprobante__fecha__month=mes)
        rec_q, reca_q = Q(), Q()
        for p in prefijos:
            if p[:1] == "4":
                rec_q |= Q(cuenta__codigo__startswith=p)
            elif p[:1] == "1":
                reca_q |= Q(cuenta__codigo__startswith=p)
        if rec_q:
            t = base.filter(rec_q).aggregate(d=Sum("debito"), c=Sum("credito"))
            valor = (t["c"] or CERO) - (t["d"] or CERO)
            if valor:
                EjecucionIngreso.objects.create(rubro=rubro, fecha=fecha, tipo="RECONOCIMIENTO", valor=valor,
                                                referencia=ref)
                creados += 1
        if reca_q:
            t = base.filter(reca_q, comprobante__tipo__in=["RECAUDO"]).aggregate(c=Sum("credito"), d=Sum("debito"))
            valor = (t["c"] or CERO) - (t["d"] or CERO)
            if valor:
                EjecucionIngreso.objects.create(rubro=rubro, fecha=fecha, tipo="RECAUDO", valor=valor, referencia=ref)
                creados += 1
    return creados


# ------------------------------------------------------------------------------ informes
def _agregar(rubros, campos):
    """Suma los rubros de detalle en sus agregadores por prefijo del código."""
    filas = {r.codigo: {"rubro": r, **{c: CERO for c in campos}} for r in rubros}
    detalle = [r for r in rubros if r.acepta_movimiento]
    for r in detalle:
        valores = {c: getattr(r, c) for c in campos}
        for cod, fila in filas.items():
            if r.codigo == cod or (r.codigo.startswith(cod) and not fila["rubro"].acepta_movimiento):
                for c in campos:
                    fila[c] += valores[c]
    return [filas[r.codigo] for r in rubros]


def ejecucion_gastos(anio):
    rubros = list(Rubro.objects.filter(anio=anio, tipo="GASTO").order_by("codigo"))
    filas = _agregar(rubros, ["apropiacion_inicial", "modificaciones", "definitiva", "disponibilidades",
                              "compromisos", "obligaciones", "pagos"])
    for f in filas:
        f["saldo"] = f["definitiva"] - f["disponibilidades"]
        f["reservas"] = f["compromisos"] - f["obligaciones"]  # compromisos sin obligar
        f["cxp"] = f["obligaciones"] - f["pagos"]  # cuentas por pagar presupuestales
    return filas


def ejecucion_ingresos(anio):
    rubros = list(Rubro.objects.filter(anio=anio, tipo="INGRESO").order_by("codigo"))
    filas = _agregar(rubros, ["apropiacion_inicial", "modificaciones", "definitiva", "reconocido", "recaudado"])
    for f in filas:
        f["por_recaudar"] = f["definitiva"] - f["recaudado"]
        f["pct"] = (f["recaudado"] * 100 / f["definitiva"]).quantize(Decimal("0.1")) if f["definitiva"] else CERO
    return filas
