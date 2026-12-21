from decimal import Decimal

from django.db import transaction

from contabilidad.services import registrar
from core.models import Consecutivo

from .models import Abono, ObligacionEspecial, Proceso


class ErrorCartera(Exception):
    pass


@transaction.atomic
def crear_obligacion(ob, usuario=None):
    ob.numero = Consecutivo.siguiente("OTRA_CARTERA", "OC")
    ob.comprobante = registrar("AJUSTE", f"Otra cartera {ob.numero} {ob.concepto}",
                               [("FINANCIACIONES", ob.valor, 0), (ob.cuenta_ingreso, 0, ob.valor)], fecha=ob.fecha,
                               referencia=ob.numero, usuario=usuario, tercero_ref=ob.tercero)
    ob.save()
    return ob


@transaction.atomic
def abonar(ob, valor, cuenta_bancaria, fecha, usuario=None):
    from contabilidad.services import cuenta
    from tesoreria.models import ReciboCaja
    from tesoreria.services import registrar_recibo

    if valor <= 0 or valor > ob.saldo:
        raise ErrorCartera(f"El abono debe estar entre 1 y {ob.saldo}.")
    r = registrar_recibo(ReciboCaja(fecha=fecha, tercero=ob.tercero, cuenta_bancaria=cuenta_bancaria,
                                    cuenta_credito=cuenta("FINANCIACIONES"), concepto=f"Abono {ob.numero} {ob.concepto}",
                                    valor=valor), usuario)
    Abono.objects.create(obligacion=ob, fecha=fecha, valor=valor, recibo=r)
    if ob.saldo <= 0:
        ob.estado = "PAGADA"
        ob.save(update_fields=["estado"])
    return r


def proceso_desde_suscriptor(suscriptor, usuario=None):
    """Abre un proceso persuasivo con la deuda vencida del suscriptor."""
    from django.utils import timezone

    pendientes = list(suscriptor.facturas_pendientes().order_by("fecha_vencimiento"))
    if not pendientes:
        raise ErrorCartera("El suscriptor no tiene facturas pendientes.")
    capital = sum((f.saldo for f in pendientes), Decimal("0"))
    return Proceso.objects.create(
        origen="SERVICIOS", deudor=suscriptor.nombre, documento=suscriptor.numero_documento,
        direccion=suscriptor.direccion, suscriptor=suscriptor, funcionario=usuario,
        titulo="Facturas de servicios públicos: " + ", ".join(f.numero for f in pendientes),
        fecha_titulo=pendientes[0].fecha_vencimiento or timezone.localdate(), capital=capital)
