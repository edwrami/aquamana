import calendar
import csv
import datetime
import io
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Sum

from contabilidad.models import Movimiento, VigenciaFiscal
from contabilidad.services import registrar, reversar
from core.models import Consecutivo, Empresa
from core.utils import redondear

from .models import (Conciliacion, CuentaPorPagar, DetalleEgreso, Egreso, LineaExtracto, MovimientoConciliado,
                     ReciboCaja, RetencionPracticada)

CERO = Decimal("0")
CLAVE_RETENCION = {"RENTA": "RETEFUENTE", "IVA": "RETEIVA", "ICA": "RETEICA"}


class ErrorTesoreria(Exception):
    pass


# ------------------------------------------------------------------------------ retenciones
def calcular_retenciones(tercero, subtotal, iva, conceptos, fecha):
    """Devuelve [(concepto, base, tarifa, valor)] aplicando bases mínimas en UVT y la condición del tercero."""
    empresa = Empresa.get()
    uvt = VigenciaFiscal.uvt_de(fecha)
    resultado = []
    for c in conceptos:
        if not c.activo:
            continue
        if c.impuesto == "RENTA" and (not empresa.agente_retencion or tercero.autorretenedor or tercero.regimen_simple):
            continue
        if c.impuesto == "IVA" and (not empresa.agente_reteiva or not tercero.responsable_iva or not iva):
            continue
        if c.impuesto == "ICA" and not empresa.agente_reteica:
            continue
        base = iva if c.base_sobre == "IVA" else subtotal
        if base <= 0:
            continue
        if c.base_minima_uvt and uvt and base < c.base_minima_uvt * uvt:
            continue
        tarifa = c.tarifa_para(tercero)
        valor = redondear(base * tarifa / 100)
        if valor > 0:
            resultado.append((c, base, tarifa, valor))
    return resultado


# ------------------------------------------------------------------------------ cuentas por pagar
@transaction.atomic
def causar_cxp(cxp, conceptos=(), usuario=None, lineas_debito=None, rubro=None):
    """Causa una cuenta por pagar: calcula retenciones, contabiliza y (si aplica) crea la obligación presupuestal.

    lineas_debito: [(cuenta, valor)] para repartir el débito (p. ej. varias cuentas de inventario); si se omite,
    todo va a cxp.cuenta_debito.
    """
    from presupuesto import services as ppto

    if cxp.subtotal <= 0:
        raise ErrorTesoreria("El valor de la cuenta por pagar debe ser positivo.")
    empresa = Empresa.get()
    if ppto.activo() and not cxp.registro_presupuestal_id:
        raise ErrorTesoreria("La empresa maneja presupuesto: la cuenta por pagar requiere un registro presupuestal "
                             "(RP) vigente.")
    if not cxp.numero:
        cxp.numero = Consecutivo.siguiente("CXP", "CXP")
    cxp.creado_por = usuario if usuario and usuario.is_authenticated else None
    cxp.save()
    if conceptos:
        cxp.conceptos_retencion.set(conceptos)
    retenciones = calcular_retenciones(cxp.tercero, cxp.subtotal, cxp.iva, list(cxp.conceptos_retencion.all()),
                                       cxp.fecha)
    cxp.retenciones.all().delete()
    for c, base, tarifa, valor in retenciones:
        RetencionPracticada.objects.create(cuenta_por_pagar=cxp, concepto=c, base=base, tarifa=tarifa, valor=valor)
    cxp.total_retenciones = sum((r[3] for r in retenciones), CERO)
    cxp.neto_pagar = cxp.subtotal + cxp.iva - cxp.total_retenciones
    if cxp.neto_pagar < 0:
        raise ErrorTesoreria("Las retenciones superan el valor de la cuenta por pagar.")

    iva_descontable = cxp.iva_descontable and empresa.responsable_iva
    lineas = []
    if lineas_debito:
        for cta, valor in lineas_debito:
            lineas.append((cta, valor, 0, cxp.descripcion))
        if not iva_descontable and cxp.iva:
            lineas.append((lineas_debito[0][0], cxp.iva, 0, "IVA mayor valor"))
    else:
        lineas.append((cxp.cuenta_debito, cxp.subtotal + (CERO if iva_descontable else cxp.iva), 0, cxp.descripcion))
    if iva_descontable and cxp.iva:
        lineas.append(("IVA_DESCONTABLE", cxp.iva, 0, "IVA descontable"))
    for c, base, tarifa, valor in retenciones:
        lineas.append((c.cuenta or CLAVE_RETENCION[c.impuesto], 0, valor, f"{c.nombre} {tarifa}%", base))
    lineas.append(("CXP", 0, cxp.neto_pagar, f"{cxp.documento_soporte}"))
    cxp.comprobante = registrar("CAUSACION", f"Causación {cxp.numero} {cxp.descripcion}", lineas, fecha=cxp.fecha,
                                referencia=cxp.documento_soporte, usuario=usuario, tercero_ref=cxp.tercero)
    cxp.save()
    if ppto.activo() and cxp.registro_presupuestal_id:
        ppto.obligar(cxp, cxp.registro_presupuestal, cxp.total, rubro or cxp.rubro)
    return cxp


@transaction.atomic
def anular_cxp(cxp, usuario=None, motivo=""):
    if cxp.estado == "ANULADA":
        return
    if cxp.pagado > 0:
        raise ErrorTesoreria("La cuenta por pagar tiene pagos: anule primero los comprobantes de egreso.")
    reversar(cxp.comprobante, f"Anulación {cxp.numero} {motivo}", usuario=usuario)
    cxp.obligaciones.update(anulada=True)
    cxp.estado = "ANULADA"
    cxp.save(update_fields=["estado"])


def _estado_cxp(cxp):
    if cxp.pagado <= 0:
        cxp.estado = "CAUSADA"
    elif cxp.pagado >= cxp.neto_pagar:
        cxp.estado = "PAGADA"
    else:
        cxp.estado = "PARCIAL"


# ------------------------------------------------------------------------------ egresos
@transaction.atomic
def registrar_egreso(tercero, cuenta_bancaria, pagos, concepto, medio="TRANSFERENCIA", numero_cheque="",
                     fecha=None, usuario=None):
    """pagos: [(cuenta_por_pagar, valor)]"""
    from presupuesto import services as ppto

    fecha = fecha or datetime.date.today()
    if not pagos:
        raise ErrorTesoreria("Seleccione al menos una cuenta por pagar.")
    total = CERO
    for cxp, valor in pagos:
        cxp.refresh_from_db()
        if cxp.tercero_id != tercero.pk:
            raise ErrorTesoreria(f"{cxp.numero} no es de {tercero.nombre}.")
        if cxp.estado in ("ANULADA", "PAGADA"):
            raise ErrorTesoreria(f"{cxp.numero} está {cxp.get_estado_display().lower()}.")
        if valor <= 0 or valor > cxp.saldo:
            raise ErrorTesoreria(f"El pago a {cxp.numero} debe estar entre 1 y {cxp.saldo}.")
        total += valor
    egreso = Egreso.objects.create(numero=Consecutivo.siguiente("EGRESO", "CE"), fecha=fecha, tercero=tercero,
                                   cuenta_bancaria=cuenta_bancaria, medio=medio, numero_cheque=numero_cheque,
                                   concepto=concepto, valor=total,
                                   creado_por=usuario if usuario and usuario.is_authenticated else None)
    lineas = []
    for cxp, valor in pagos:
        DetalleEgreso.objects.create(egreso=egreso, cuenta_por_pagar=cxp, valor=valor)
        cxp.pagado += valor
        _estado_cxp(cxp)
        cxp.save(update_fields=["pagado", "estado"])
        lineas.append(("CXP", valor, 0, cxp.numero))
        if ppto.activo():
            ppto.pagar(egreso, cxp, valor)
    lineas.append((cuenta_bancaria.cuenta_contable, 0, total, f"{medio} {numero_cheque}".strip()))
    egreso.comprobante = registrar("EGRESO", f"Egreso {egreso.numero} {concepto}", lineas, fecha=fecha,
                                   referencia=egreso.numero, usuario=usuario, tercero_ref=tercero)
    egreso.save(update_fields=["comprobante"])
    return egreso


@transaction.atomic
def anular_egreso(egreso, usuario=None, motivo=""):
    if egreso.estado == "ANULADO":
        return
    for d in egreso.detalle.select_related("cuenta_por_pagar"):
        cxp = d.cuenta_por_pagar
        cxp.pagado -= d.valor
        _estado_cxp(cxp)
        cxp.save(update_fields=["pagado", "estado"])
    egreso.pagos_presupuestales.update(anulado=True)
    reversar(egreso.comprobante, f"Anulación egreso {egreso.numero} {motivo}", usuario=usuario)
    egreso.estado = "ANULADO"
    egreso.save(update_fields=["estado"])


# ------------------------------------------------------------------------------ recibos de caja
@transaction.atomic
def registrar_recibo(recibo, usuario=None):
    from presupuesto.models import EjecucionIngreso

    if recibo.valor <= 0:
        raise ErrorTesoreria("El valor debe ser positivo.")
    recibo.numero = Consecutivo.siguiente("RECIBO_CAJA", "RC")
    recibo.creado_por = usuario if usuario and usuario.is_authenticated else None
    recibo.comprobante = registrar(
        "INGRESO", f"Recibo de caja {recibo.numero} {recibo.concepto}",
        [(recibo.cuenta_bancaria.cuenta_contable, recibo.valor, 0), (recibo.cuenta_credito, 0, recibo.valor)],
        fecha=recibo.fecha, referencia=recibo.numero, usuario=usuario, tercero_ref=recibo.tercero)
    recibo.save()
    if recibo.rubro_id:
        for tipo in ("RECONOCIMIENTO", "RECAUDO"):
            EjecucionIngreso.objects.create(rubro=recibo.rubro, fecha=recibo.fecha, tipo=tipo, valor=recibo.valor,
                                            referencia=recibo.numero)
    return recibo


@transaction.atomic
def anular_recibo(recibo, usuario=None):
    from presupuesto.models import EjecucionIngreso

    if recibo.estado == "ANULADO":
        return
    reversar(recibo.comprobante, f"Anulación recibo {recibo.numero}", usuario=usuario)
    EjecucionIngreso.objects.filter(referencia=recibo.numero).delete()
    recibo.estado = "ANULADO"
    recibo.save(update_fields=["estado"])


# ------------------------------------------------------------------------------ conciliación bancaria
def _decimal(texto):
    t = str(texto).strip().replace("$", "").replace(" ", "")
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    return Decimal(t)


def _fecha(texto):
    texto = texto.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%m/%d/%Y"):
        try:
            return datetime.datetime.strptime(texto, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Fecha no reconocida: {texto}")


def importar_extracto(conciliacion, contenido):
    """CSV del banco: fecha ; descripción ; referencia ; valor   (o débito ; crédito como 4ª y 5ª columna)."""
    muestra = contenido[:2048]
    delim = ";" if muestra.count(";") >= muestra.count(",") else ","
    creadas = 0
    for row in csv.reader(io.StringIO(contenido), delimiter=delim):
        if len(row) < 4:
            continue
        try:
            fecha = _fecha(row[0])
            if len(row) >= 5 and row[4].strip():
                valor = _decimal(row[4] or 0) - _decimal(row[3] or 0)  # crédito − débito
            else:
                valor = _decimal(row[3])
        except (ValueError, InvalidOperation):
            continue  # encabezados o filas de totales
        LineaExtracto.objects.create(conciliacion=conciliacion, fecha=fecha, descripcion=row[1][:255],
                                     referencia=row[2][:60], valor=valor)
        creadas += 1
    return creadas


def movimientos_banco(conciliacion):
    cb = conciliacion.cuenta_bancaria
    fin = datetime.date(conciliacion.anio, conciliacion.mes,
                        calendar.monthrange(conciliacion.anio, conciliacion.mes)[1])
    return (Movimiento.objects.filter(cuenta=cb.cuenta_contable, comprobante__fecha__lte=fin)
            .select_related("comprobante").order_by("comprobante__fecha", "id"))


@transaction.atomic
def auto_conciliar(conciliacion, dias=5):
    """Cruza líneas del extracto con movimientos de libros por valor exacto y fecha cercana."""
    cruzadas = 0
    pendientes_libros = [m for m in movimientos_banco(conciliacion)
                         if not hasattr(m, "conciliado") and not hasattr(m, "linea_extracto")]
    for linea in conciliacion.lineas.filter(movimiento__isnull=True):
        for m in pendientes_libros:
            valor_libros = m.debito - m.credito
            if valor_libros == linea.valor and abs((m.comprobante.fecha - linea.fecha).days) <= dias:
                linea.movimiento = m
                linea.save(update_fields=["movimiento"])
                MovimientoConciliado.objects.get_or_create(conciliacion=conciliacion, movimiento=m)
                pendientes_libros.remove(m)
                cruzadas += 1
                break
    return cruzadas


def resumen_conciliacion(conciliacion):
    movs = list(movimientos_banco(conciliacion))
    saldo_libros = sum((m.debito - m.credito for m in movs), CERO)
    conciliados = set(MovimientoConciliado.objects.filter(movimiento__in=movs).values_list("movimiento_id", flat=True))
    libros_pend = [m for m in movs if m.pk not in conciliados]
    extracto_pend = list(conciliacion.lineas.filter(movimiento__isnull=True))
    consignaciones_transito = sum((m.debito for m in libros_pend), CERO)
    cheques_pendientes = sum((m.credito for m in libros_pend), CERO)
    notas_credito = sum((l.valor for l in extracto_pend if l.valor > 0), CERO)
    notas_debito = -sum((l.valor for l in extracto_pend if l.valor < 0), CERO)
    saldo_conciliado = saldo_libros - consignaciones_transito + cheques_pendientes + notas_credito - notas_debito
    return {
        "saldo_libros": saldo_libros, "libros_pend": libros_pend, "extracto_pend": extracto_pend,
        "consignaciones_transito": consignaciones_transito, "cheques_pendientes": cheques_pendientes,
        "notas_credito": notas_credito, "notas_debito": notas_debito, "saldo_conciliado": saldo_conciliado,
        "diferencia": conciliacion.saldo_extracto - saldo_conciliado,
    }


# ------------------------------------------------------------------------------ certificados
def certificado_retenciones(tercero, anio):
    filas = (RetencionPracticada.objects.filter(cuenta_por_pagar__tercero=tercero, cuenta_por_pagar__fecha__year=anio)
             .exclude(cuenta_por_pagar__estado="ANULADA")
             .values("concepto__impuesto", "concepto__nombre", "tarifa")
             .annotate(base=Sum("base"), valor=Sum("valor")).order_by("concepto__impuesto", "concepto__nombre"))
    return list(filas)
