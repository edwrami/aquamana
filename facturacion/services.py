from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

from contabilidad import services as conta
from contabilidad.puc import CUENTA_POR_CONCEPTO
from core.models import Consecutivo, Empresa
from core.utils import redondear
from lecturas.models import Lectura, Periodo
from lecturas.services import consumo_promedio
from suscriptores.models import Suscriptor
from tarifas.calculo import liquidar
from tarifas.models import Tarifa

from .models import CargoAdicional, DetalleFactura, Factura

CERO = Decimal("0")


class ErrorFacturacion(Exception):
    pass


def _linea(tipo, concepto, valor, cantidad=1, unitario=None):
    valor = redondear(valor)
    return {"tipo": tipo, "concepto": concepto, "cantidad": Decimal(cantidad),
            "valor_unitario": Decimal(unitario if unitario is not None else valor), "valor": valor}


@transaction.atomic
def generar_factura(suscriptor, periodo, usuario=None, empresa=None):
    empresa = empresa or Empresa.get()
    if Factura.objects.filter(suscriptor=suscriptor, periodo=periodo).exclude(estado=Factura.ANULADA).exists():
        raise ErrorFacturacion(f"{suscriptor.codigo} ya tiene factura en {periodo}.")
    if suscriptor.estado not in Suscriptor.ESTADOS_FACTURABLES:
        raise ErrorFacturacion(f"{suscriptor.codigo} está {suscriptor.get_estado_display().lower()}.")
    agua = suscriptor.servicio_acueducto or suscriptor.servicio_alcantarillado
    tarifa = Tarifa.para(suscriptor.uso, suscriptor.estrato, periodo.fecha_fin) if agua else None
    if agua and not tarifa:
        raise ErrorFacturacion(f"No hay tarifa vigente para {suscriptor.clase_uso} ({suscriptor.codigo}).")

    # 1. Consumo
    lectura = Lectura.objects.filter(suscriptor=suscriptor, periodo=periodo).first()
    if lectura:
        consumo, tipo_consumo = lectura.consumo_facturado, lectura.tipo_consumo
    elif suscriptor.estado == Suscriptor.SUSPENDIDO:
        consumo, tipo_consumo = 0, "ESTIMADO"
    else:
        consumo, tipo_consumo = consumo_promedio(suscriptor, periodo, empresa.meses_promedio), "ESTIMADO"

    # 2. Servicios (cargo fijo, rangos, subsidio / contribución)
    lineas = liquidar(tarifa, consumo, empresa, suscriptor.servicio_acueducto,
                      suscriptor.servicio_alcantarillado) if agua else []
    if suscriptor.servicio_aseo and empresa.servicio_aseo:
        from aseo.calculo import SinTarifaAseo
        from aseo.calculo import liquidar as liquidar_aseo
        try:
            lineas += liquidar_aseo(suscriptor, periodo.fecha_fin)
        except SinTarifaAseo as e:
            raise ErrorFacturacion(str(e))

    # 3. Intereses de mora sobre saldo vencido
    vencido = (suscriptor.facturas_pendientes().filter(fecha_vencimiento__lt=periodo.fecha_emision)
               .aggregate(t=Sum("saldo"))["t"] or CERO)
    if vencido > 0 and empresa.tasa_mora_mensual > 0:
        interes = vencido * empresa.tasa_mora_mensual / 100
        if redondear(interes) > 0:
            lineas.append(_linea("INTERES_MORA", f"Intereses de mora ({empresa.tasa_mora_mensual}% sobre "
                                                 f"{redondear(vencido):,.0f})".replace(",", "."), interes))

    # 4. Cuota de acuerdos de pago vigentes
    cuotas = []
    for acuerdo in suscriptor.acuerdos.filter(estado="VIGENTE"):
        cuota = acuerdo.cuotas.filter(factura__isnull=True).order_by("numero").first()
        if cuota:
            cuotas.append(cuota)
            etiqueta = f"acuerdo {acuerdo.numero} cuota {cuota.numero}/{acuerdo.numero_cuotas}"
            lineas.append(_linea("CUOTA_CAPITAL", f"Capital {etiqueta}", cuota.capital))
            if cuota.interes > 0:
                lineas.append(_linea("CUOTA_INTERES", f"Interés {etiqueta}", cuota.interes))

    # 5. Cargos adicionales pendientes
    cargos = list(suscriptor.cargos_adicionales.filter(factura__isnull=True))
    for c in cargos:
        lineas.append(_linea("CARGO_ADICIONAL", c.concepto, c.valor))

    # 6. Saldo a favor
    total = sum((l["valor"] for l in lineas), CERO)
    aplicar_favor = min(suscriptor.saldo_favor, max(total, CERO))
    if aplicar_favor > 0:
        lineas.append(_linea("SALDO_FAVOR", "Saldo a favor aplicado", -aplicar_favor))
        total -= aplicar_favor
        suscriptor.saldo_favor -= aplicar_favor
        suscriptor.save(update_fields=["saldo_favor"])

    deuda_anterior = suscriptor.deuda_total
    factura = Factura.objects.create(
        numero=Consecutivo.siguiente("FACTURA", empresa.prefijo_factura, 8),
        suscriptor=suscriptor, periodo=periodo, lectura=lectura,
        fecha_emision=periodo.fecha_emision, fecha_vencimiento=periodo.fecha_vencimiento,
        consumo_m3=consumo, tipo_consumo=tipo_consumo, total_mes=total, deuda_anterior=deuda_anterior,
        total_pagar=total + deuda_anterior, saldo=total, creada_por=usuario)
    factura.actualizar_estado()
    DetalleFactura.objects.bulk_create([DetalleFactura(factura=factura, **l) for l in lineas])
    for c in cargos:
        c.factura = factura
        c.save(update_fields=["factura"])
    for cuota in cuotas:
        cuota.factura = factura
        cuota.save(update_fields=["factura"])
        if not cuota.acuerdo.cuotas.filter(factura__isnull=True).exists():
            cuota.acuerdo.estado = "CUMPLIDO"
            cuota.acuerdo.save(update_fields=["estado"])

    # 7. Contabilización: Db CxC / Cr ingresos (los valores negativos se debitan a su cuenta)
    asiento = [("CXC", total, 0)] if total >= 0 else [("CXC", 0, -total)]
    for l in lineas:
        clave = CUENTA_POR_CONCEPTO[l["tipo"]]
        asiento.append((clave, 0, l["valor"]) if l["valor"] >= 0 else (clave, -l["valor"], 0))
    factura.comprobante = conta.registrar(
        "FACTURACION", f"Factura {factura.numero} periodo {periodo}", asiento, fecha=periodo.fecha_emision,
        referencia=factura.numero, usuario=usuario, tercero=str(suscriptor))
    factura.save()
    return factura


def generar_periodo(periodo, usuario=None, ruta=None):
    """Facturación masiva de un periodo. Devuelve (creadas, errores)."""
    if periodo.estado == Periodo.CERRADO:
        raise ErrorFacturacion("El periodo está cerrado.")
    empresa = Empresa.get()
    qs = Suscriptor.objects.filter(estado__in=Suscriptor.ESTADOS_FACTURABLES)
    if ruta:
        qs = qs.filter(ruta=ruta)
    ya = set(Factura.objects.filter(periodo=periodo).exclude(estado=Factura.ANULADA)
             .values_list("suscriptor_id", flat=True))
    creadas, errores = 0, []
    for s in qs.exclude(pk__in=ya).order_by("ruta__codigo", "orden_ruta"):
        try:
            generar_factura(s, periodo, usuario, empresa)
            creadas += 1
        except ErrorFacturacion as e:
            errores.append(str(e))
    if not ruta and periodo.estado == Periodo.ABIERTO:
        periodo.estado = Periodo.FACTURADO
        periodo.save(update_fields=["estado"])
    return creadas, errores


@transaction.atomic
def anular_factura(factura, motivo, usuario=None):
    if factura.estado == Factura.ANULADA:
        raise ErrorFacturacion("La factura ya está anulada.")
    if factura.estado == Factura.FINANCIADA:
        raise ErrorFacturacion("La factura está incluida en un acuerdo de pago.")
    if factura.aplicaciones.filter(pago__estado="APLICADO").exists():
        raise ErrorFacturacion("La factura tiene pagos aplicados; anule primero los pagos.")
    favor = -(factura.detalles.filter(tipo="SALDO_FAVOR").aggregate(t=Sum("valor"))["t"] or CERO)
    if favor:
        s = factura.suscriptor
        s.saldo_favor += favor
        s.save(update_fields=["saldo_favor"])
    CargoAdicional.objects.filter(factura=factura).update(factura=None)
    for cuota in factura.cuotas_acuerdo.select_related("acuerdo"):
        cuota.factura = None
        cuota.save(update_fields=["factura"])
        if cuota.acuerdo.estado == "CUMPLIDO":
            cuota.acuerdo.estado = "VIGENTE"
            cuota.acuerdo.save(update_fields=["estado"])
    conta.reversar(factura.comprobante, f"Anulación factura {factura.numero}: {motivo}", usuario)
    factura.estado = Factura.ANULADA
    factura.saldo = CERO
    factura.motivo_anulacion = motivo
    factura.save()
    return factura
