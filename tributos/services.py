from decimal import Decimal

from django.db import transaction

from contabilidad.services import cuenta, registrar
from core.models import Consecutivo
from core.utils import redondear

from .models import Liquidacion, PagoTributo, ParametrosTributarios, Predio, TarifaPredial

CERO = Decimal("0")


class ErrorTributo(Exception):
    pass


def _parametros(anio):
    p = ParametrosTributarios.objects.filter(anio=anio).first()
    if not p:
        raise ErrorTributo(f"Registre los parámetros tributarios de la vigencia {anio}.")
    return p


def _contabilizar(l, usuario):
    impuesto_clave, ingreso = ("IMPUESTOS_POR_COBRAR", "INGRESO_PREDIAL") if l.tipo == "PREDIAL" else \
        ("ICA_POR_COBRAR", "INGRESO_ICA")
    lineas = [(impuesto_clave, l.total, 0), (ingreso, 0, l.impuesto - l.retenciones)]
    if l.avisos:
        lineas.append(("INGRESO_AVISOS", 0, l.avisos))
    if l.sobretasa_ambiental:
        lineas.append(("SOBRETASA_AMBIENTAL", 0, l.sobretasa_ambiental))
    if l.sobretasa_bomberil:
        lineas.append(("SOBRETASA_BOMBERIL", 0, l.sobretasa_bomberil))
    return registrar("FACTURACION", f"{l.get_tipo_display()} {l.numero} vigencia {l.anio}", lineas,
                     referencia=l.numero, usuario=usuario, tercero_ref=l.tercero)


@transaction.atomic
def liquidar_predial(predio, anio, usuario=None):
    p = _parametros(anio)
    if predio.exento:
        raise ErrorTributo(f"El predio {predio} está exento.")
    if Liquidacion.objects.filter(tipo="PREDIAL", predio=predio, anio=anio).exclude(estado="ANULADA").exists():
        raise ErrorTributo(f"El predio {predio.codigo_catastral} ya está liquidado para {anio}.")
    t = (TarifaPredial.objects.filter(anio=anio, destino=predio.destino, avaluo_desde__lte=predio.avaluo,
                                      avaluo_hasta__gte=predio.avaluo)
         .filter(estrato__in=[predio.estrato] if predio.estrato else []).first()
         or TarifaPredial.objects.filter(anio=anio, destino=predio.destino, estrato__isnull=True,
                                         avaluo_desde__lte=predio.avaluo, avaluo_hasta__gte=predio.avaluo).first())
    if not t:
        raise ErrorTributo(f"No hay tarifa predial {anio} para {predio.get_destino_display()} con avalúo {predio.avaluo}.")
    impuesto = redondear(predio.avaluo * t.tarifa_por_mil / 1000)
    amb = redondear(predio.avaluo * p.sobretasa_ambiental_por_mil / 1000)
    bomb = redondear(impuesto * p.sobretasa_bomberil_pct / 100)
    l = Liquidacion(tipo="PREDIAL", anio=anio, predio=predio, tercero=predio.propietario, base=predio.avaluo,
                    tarifa_por_mil=t.tarifa_por_mil, impuesto=impuesto, sobretasa_ambiental=amb,
                    sobretasa_bomberil=bomb, total=impuesto + amb + bomb, vencimiento=p.fecha_vencimiento_predial,
                    numero=Consecutivo.siguiente(f"PREDIAL_{anio}", f"PR{anio}", 6))
    l.save()
    l.comprobante = _contabilizar(l, usuario)
    l.save(update_fields=["comprobante"])
    return l


def liquidar_predial_masivo(anio, usuario=None):
    ok, errores = 0, []
    for predio in Predio.objects.filter(activo=True, exento=False):
        try:
            liquidar_predial(predio, anio, usuario)
            ok += 1
        except ErrorTributo as e:
            errores.append(str(e))
    return ok, errores


@transaction.atomic
def declarar_ica(est, anio, ingresos_brutos, deducciones=CERO, retenciones=CERO, usuario=None):
    p = _parametros(anio)
    base = max(Decimal(ingresos_brutos) - Decimal(deducciones), CERO)
    impuesto = redondear(base * est.tarifa_por_mil / 1000)
    avisos = redondear(impuesto * p.avisos_tableros_pct / 100) if est.avisos else CERO
    bomb = redondear(impuesto * p.sobretasa_bomberil_pct / 100)
    total = max(impuesto + avisos + bomb - Decimal(retenciones), CERO)
    l = Liquidacion(tipo="ICA", anio=anio, establecimiento=est, tercero=est.contribuyente, base=base,
                    ingresos_brutos=ingresos_brutos, deducciones=deducciones, tarifa_por_mil=est.tarifa_por_mil,
                    impuesto=impuesto, avisos=avisos, sobretasa_bomberil=bomb, retenciones=retenciones, total=total,
                    vencimiento=p.fecha_vencimiento_ica, numero=Consecutivo.siguiente(f"ICA_{anio}", f"IC{anio}", 6))
    l.save()
    l.comprobante = _contabilizar(l, usuario)
    l.save(update_fields=["comprobante"])
    return l


def valor_a_pagar(l, fecha):
    """Saldo con descuento por pronto pago (predial) o con intereses de mora."""
    p = ParametrosTributarios.objects.filter(anio=l.anio).first()
    descuento = CERO
    if l.tipo == "PREDIAL" and p and p.fecha_limite_descuento and fecha <= p.fecha_limite_descuento and not l.pagado:
        descuento = redondear(l.impuesto * p.descuento_pronto_pago_pct / 100)
    return l.saldo - descuento, descuento, l.intereses(fecha)


@transaction.atomic
def pagar(l, cuenta_bancaria, fecha, usuario=None):
    from tesoreria.models import ReciboCaja
    from tesoreria.services import registrar_recibo

    valor, descuento, intereses = valor_a_pagar(l, fecha)
    if valor <= 0:
        raise ErrorTributo("La liquidación no tiene saldo.")
    clave = "IMPUESTOS_POR_COBRAR" if l.tipo == "PREDIAL" else "ICA_POR_COBRAR"
    r = registrar_recibo(ReciboCaja(fecha=fecha, tercero=l.tercero, cuenta_bancaria=cuenta_bancaria,
                                    cuenta_credito=cuenta(clave), concepto=f"Pago {l}", valor=valor + intereses),
                         usuario)
    if intereses:  # los intereses van al ingreso financiero, no a la cuenta por cobrar
        registrar("AJUSTE", f"Intereses de mora {l.numero}", [(clave, intereses, 0), ("INTERESES", 0, intereses)],
                  fecha=fecha, usuario=usuario, tercero_ref=l.tercero)
    if descuento:
        registrar("AJUSTE", f"Descuento pronto pago {l.numero}",
                  [("INGRESO_PREDIAL", descuento, 0), (clave, 0, descuento)], fecha=fecha, usuario=usuario,
                  tercero_ref=l.tercero)
    PagoTributo.objects.create(liquidacion=l, fecha=fecha, valor=valor + descuento, intereses=intereses, recibo=r)
    l.estado = "PAGADA" if l.saldo <= 0 else "PARCIAL"
    l.save(update_fields=["estado"])
    return r
