from decimal import Decimal

from django.db import transaction

from contabilidad import services as conta
from core.models import Consecutivo

from .models import AplicacionPago, Pago

CERO = Decimal("0")


class ErrorRecaudo(Exception):
    pass


def _cuenta_destino(pago):
    return "CAJA" if pago.medio == "EFECTIVO" and pago.punto.tipo == "CAJA" else "BANCOS"


@transaction.atomic
def registrar_pago(suscriptor, valor, punto, medio="EFECTIVO", fecha=None, factura=None, referencia="",
                   usuario=None, observacion=""):
    """Registra un pago y lo aplica a las facturas pendientes más antiguas (FIFO).

    El excedente queda como saldo a favor del suscriptor.
    """
    from facturacion.models import Factura

    valor = Decimal(valor)
    if valor <= 0:
        raise ErrorRecaudo("El valor del pago debe ser mayor que cero.")
    kwargs = {"fecha": fecha} if fecha else {}
    pago = Pago.objects.create(
        numero=Consecutivo.siguiente("RECIBO", "RC", 8), suscriptor=suscriptor, factura=factura, valor=valor,
        medio=medio, punto=punto, referencia=referencia, registrado_por=usuario, observacion=observacion, **kwargs)

    restante = valor
    pendientes = (Factura.objects.select_for_update().filter(suscriptor=suscriptor, saldo__gt=0,
                                                             estado__in=[Factura.PENDIENTE, Factura.PARCIAL])
                  .order_by("periodo__anio", "periodo__mes", "id"))
    for f in pendientes:
        if restante <= 0:
            break
        aplica = min(restante, f.saldo)
        AplicacionPago.objects.create(pago=pago, factura=f, valor=aplica)
        f.saldo -= aplica
        f.actualizar_estado()
        f.save(update_fields=["saldo", "estado"])
        restante -= aplica

    asiento = [(_cuenta_destino(pago), valor, 0), ("CXC", 0, valor - restante)]
    if restante > 0:
        pago.abono_saldo_favor = restante
        suscriptor.saldo_favor += restante
        suscriptor.save(update_fields=["saldo_favor"])
        asiento.append(("ANTICIPOS", 0, restante))
    pago.comprobante = conta.registrar("RECAUDO", f"Recibo {pago.numero} - {punto}", asiento, fecha=pago.fecha,
                                       referencia=pago.numero, usuario=usuario, tercero=str(suscriptor))
    pago.save()

    # Si estaba suspendido y quedó al día, se genera la orden de reconexión.
    from operaciones.services import solicitar_reconexion_si_aplica
    solicitar_reconexion_si_aplica(suscriptor, usuario)
    return pago


@transaction.atomic
def anular_pago(pago, motivo, usuario=None):
    if pago.estado == Pago.ANULADO:
        raise ErrorRecaudo("El pago ya está anulado.")
    s = pago.suscriptor
    if pago.abono_saldo_favor > s.saldo_favor:
        raise ErrorRecaudo("El saldo a favor generado por este pago ya fue utilizado en una factura.")
    for ap in pago.aplicaciones.select_related("factura"):
        f = ap.factura
        if f.estado == f.FINANCIADA:
            raise ErrorRecaudo(f"La factura {f.numero} ya fue incluida en un acuerdo de pago.")
        f.saldo += ap.valor
        f.actualizar_estado()
        f.save(update_fields=["saldo", "estado"])
    if pago.abono_saldo_favor:
        s.saldo_favor -= pago.abono_saldo_favor
        s.save(update_fields=["saldo_favor"])
    conta.reversar(pago.comprobante, f"Anulación recibo {pago.numero}: {motivo}", usuario)
    pago.estado = Pago.ANULADO
    pago.observacion = f"ANULADO: {motivo}"[:255]
    pago.save()
    return pago
