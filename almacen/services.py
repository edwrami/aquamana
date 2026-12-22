import calendar
import datetime
from collections import defaultdict
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from contabilidad.services import registrar, reversar
from core.models import Consecutivo
from operaciones.models import MovimientoInventario

from .models import (Activo, Depreciacion, DetalleDepreciacion, DocumentoAlmacen, Existencia, ItemDocumento,
                     ItemToma, MovimientoActivo, TomaFisica)

CERO = Decimal("0")
KARDEX = {"ENTRADA_COMPRA": "ENTRADA", "ENTRADA_DONACION": "ENTRADA", "DEVOLUCION": "ENTRADA",
          "AJUSTE_POS": "AJUSTE_POS", "SALIDA_CONSUMO": "SALIDA", "SALIDA_ORDEN": "SALIDA", "BAJA": "AJUSTE_NEG",
          "AJUSTE_NEG": "AJUSTE_NEG"}


class ErrorAlmacen(Exception):
    pass


def _cta_inv(material):
    return material.cuenta_inventario or "INVENTARIO"


def _cta_consumo(doc, material):
    return doc.cuenta_contrapartida or material.cuenta_consumo or "COSTO_MATERIALES"


@transaction.atomic
def aprobar(doc, usuario=None):
    """Aprueba el documento: mueve el kardex, contabiliza y, en compras, causa la cuenta por pagar."""
    from tesoreria.models import CuentaPorPagar
    from tesoreria.services import causar_cxp

    doc = DocumentoAlmacen.objects.select_for_update().get(pk=doc.pk)
    if doc.estado != "BORRADOR":
        raise ErrorAlmacen("Solo se aprueban documentos en borrador.")
    items = list(doc.items.select_related("material"))
    if not items:
        raise ErrorAlmacen("El documento no tiene elementos.")
    if doc.tipo == "TRASLADO" and (not doc.bodega_destino or doc.bodega_destino_id == doc.bodega_id):
        raise ErrorAlmacen("Indique una bodega de destino diferente.")
    if doc.tipo == "ENTRADA_COMPRA" and not doc.tercero:
        raise ErrorAlmacen("La entrada por compra requiere el proveedor.")
    if doc.tipo == "SALIDA_ORDEN" and not doc.orden:
        raise ErrorAlmacen("Indique la orden de trabajo.")
    for it in items:
        if it.material.tipo_bien == "SERVICIO":
            raise ErrorAlmacen(f"{it.material} es un servicio: no se maneja en almacén.")
        if it.cantidad <= 0:
            raise ErrorAlmacen("Las cantidades deben ser positivas.")
        if doc.tipo in DocumentoAlmacen.ENTRADAS and doc.tipo != "DEVOLUCION" and it.costo_unitario <= 0 \
                and doc.tipo != "AJUSTE_POS":
            raise ErrorAlmacen(f"Indique el costo unitario de {it.material}.")

    from core.models import Empresa

    iva_al_costo = not Empresa.get().responsable_iva  # el IVA no descontable es mayor valor del inventario
    doc.numero = Consecutivo.siguiente(f"ALM_{doc.tipo}", DocumentoAlmacen.PREFIJOS[doc.tipo])
    fecha_mov = timezone.make_aware(datetime.datetime.combine(doc.fecha, datetime.datetime.now().time()))
    debitos, creditos = defaultdict(lambda: CERO), defaultdict(lambda: CERO)

    for it in items:
        if doc.tipo == "TRASLADO":
            for tipo, bodega in (("SALIDA", doc.bodega), ("ENTRADA", doc.bodega_destino)):
                m = MovimientoInventario(material=it.material, bodega=bodega, tipo=tipo, cantidad=it.cantidad,
                                         costo_unitario=it.material.costo_unitario, documento_almacen=doc,
                                         documento=doc.numero, fecha=fecha_mov, usuario=usuario,
                                         observacion=f"Traslado a {doc.bodega_destino}" if tipo == "SALIDA" else
                                         f"Traslado desde {doc.bodega}")
                m.full_clean(exclude=["documento_almacen"])
                m.save()
            continue
        costo = it.costo_unitario if doc.tipo in ("ENTRADA_COMPRA", "ENTRADA_DONACION") else None
        if costo and doc.tipo == "ENTRADA_COMPRA" and iva_al_costo and it.iva_pct:
            costo = (costo * (1 + it.iva_pct / 100)).quantize(Decimal("0.0001"))
        mov = MovimientoInventario(material=it.material, bodega=doc.bodega, tipo=KARDEX[doc.tipo],
                                   cantidad=it.cantidad, costo_unitario=costo or 0, documento_almacen=doc,
                                   orden=doc.orden, documento=doc.factura_proveedor or doc.numero, fecha=fecha_mov,
                                   usuario=usuario, observacion=doc.get_tipo_display())
        mov.full_clean(exclude=["documento_almacen"])
        mov.save()
        if not costo:  # salidas, devoluciones y ajustes quedan al costo promedio
            it.costo_unitario = mov.costo_unitario
            it.save(update_fields=["costo_unitario"])
        valor = (it.cantidad * mov.costo_unitario).quantize(Decimal("0.01"))
        inv = _cta_inv(it.material)
        if doc.tipo == "ENTRADA_COMPRA":
            # valor antes de IVA; la causación suma el IVA (descontable o al costo) y hace el crédito
            debitos[inv] += it.valor
        elif doc.tipo == "ENTRADA_DONACION":
            debitos[inv] += valor
            creditos[doc.cuenta_contrapartida or "SOBRANTES"] += valor
        elif doc.tipo == "DEVOLUCION":
            debitos[inv] += valor
            creditos[_cta_consumo(doc, it.material)] += valor
        elif doc.tipo == "AJUSTE_POS":
            debitos[inv] += valor
            creditos[doc.cuenta_contrapartida or "SOBRANTES"] += valor
        elif doc.tipo in ("SALIDA_CONSUMO", "SALIDA_ORDEN"):
            debitos[_cta_consumo(doc, it.material)] += valor
            creditos[inv] += valor
        elif doc.tipo in ("BAJA", "AJUSTE_NEG"):
            debitos[doc.cuenta_contrapartida or "FALTANTES"] += valor
            creditos[inv] += valor

    doc.estado = "APROBADO"
    doc.aprobado_por = usuario if usuario and usuario.is_authenticated else None
    if doc.orden_compra_id:  # actualiza lo recibido de la orden de compra
        oc = doc.orden_compra
        for it in items:
            ioc = oc.items.filter(material=it.material).first()
            if ioc:
                ioc.recibido += it.cantidad
                ioc.save(update_fields=["recibido"])
        oc.estado = "RECIBIDA" if all(i.pendiente <= 0 for i in oc.items.all()) else "PARCIAL"
        oc.save(update_fields=["estado"])
    if doc.tipo == "ENTRADA_COMPRA":
        subtotal = sum(debitos.values(), CERO)
        iva = sum((i.valor_iva for i in items), CERO)
        primera = next(iter(debitos))
        from contabilidad.services import cuenta
        cxp = CuentaPorPagar(tipo="COMPRA", tercero=doc.tercero, fecha=doc.fecha, vencimiento=doc.vencimiento_pago,
                             documento_soporte=doc.factura_proveedor or doc.numero,
                             descripcion=f"Compra almacén {doc.numero}", cuenta_debito=cuenta(primera),
                             subtotal=subtotal, iva=iva, iva_descontable=True,
                             registro_presupuestal=doc.registro_presupuestal)
        causar_cxp(cxp, conceptos=list(doc.conceptos_retencion.all()), usuario=usuario,
                   lineas_debito=list(debitos.items()))
        doc.cuenta_por_pagar = cxp
        doc.comprobante = cxp.comprobante
    elif doc.tipo != "TRASLADO":
        lineas = [(k, v, 0) for k, v in debitos.items()] + [(k, 0, v) for k, v in creditos.items()]
        tercero_ref = doc.tercero
        doc.comprobante = registrar("ALMACEN", f"{doc.get_tipo_display()} {doc.numero}", lineas, fecha=doc.fecha,
                                    referencia=doc.numero, usuario=usuario, tercero_ref=tercero_ref,
                                    tercero=doc.dependencia)
    doc.save()
    return doc


@transaction.atomic
def anular(doc, usuario=None, motivo=""):
    """Anula un documento aprobado con movimientos inversos en el kardex y reverso contable."""
    from tesoreria.services import anular_cxp

    if doc.estado != "APROBADO":
        raise ErrorAlmacen("Solo se anulan documentos aprobados.")
    if doc.cuenta_por_pagar_id:
        anular_cxp(doc.cuenta_por_pagar, usuario=usuario, motivo=motivo)  # falla si ya se pagó
    elif doc.comprobante_id:
        reversar(doc.comprobante, f"Anulación {doc.numero} {motivo}", usuario=usuario)
    for m in doc.movimientos.order_by("-id"):
        inverso = {"ENTRADA": "SALIDA", "AJUSTE_POS": "AJUSTE_NEG", "SALIDA": "ENTRADA", "AJUSTE_NEG": "AJUSTE_POS"}
        nuevo = MovimientoInventario(material=m.material, bodega=m.bodega, tipo=inverso[m.tipo], cantidad=m.cantidad,
                                     costo_unitario=m.costo_unitario, documento=f"ANUL {doc.numero}", usuario=usuario,
                                     observacion=f"Anulación {doc.numero}")
        nuevo.save()
    doc.estado = "ANULADO"
    doc.save(update_fields=["estado"])


def salida_a_orden(orden, material, cantidad, usuario=None, bodega=None):
    """Atajo usado desde la orden de trabajo: crea y aprueba una salida de almacén."""
    from .models import Bodega

    doc = DocumentoAlmacen.objects.create(tipo="SALIDA_ORDEN", bodega=bodega or Bodega.principal(), orden=orden,
                                          dependencia="Operaciones", creado_por=usuario,
                                          observacion=f"Materiales para {orden.numero}")
    ItemDocumento.objects.create(documento=doc, material=material, cantidad=cantidad)
    return aprobar(doc, usuario)


# ------------------------------------------------------------------------------ toma física
@transaction.atomic
def iniciar_toma(bodega, responsables=""):
    toma = TomaFisica.objects.create(bodega=bodega, responsables=responsables)
    for ex in Existencia.objects.filter(bodega=bodega).select_related("material"):
        ItemToma.objects.create(toma=toma, material=ex.material, cantidad_sistema=ex.cantidad)
    return toma


@transaction.atomic
def aplicar_toma(toma, usuario=None):
    if toma.estado != "ABIERTA":
        raise ErrorAlmacen("La toma física ya fue aplicada o anulada.")
    pos, neg = [], []
    for it in toma.items.select_related("material"):
        if it.cantidad_contada is None:
            raise ErrorAlmacen(f"Falta el conteo de {it.material}.")
        actual = Existencia.cantidad_en(it.material, toma.bodega)
        dif = it.cantidad_contada - actual
        if dif > 0:
            pos.append((it.material, dif))
        elif dif < 0:
            neg.append((it.material, -dif))
    docs = []
    for tipo, lista in (("AJUSTE_POS", pos), ("AJUSTE_NEG", neg)):
        if lista:
            d = DocumentoAlmacen.objects.create(tipo=tipo, bodega=toma.bodega, creado_por=usuario,
                                                observacion=f"Ajuste por {toma}")
            for mat, cant in lista:
                ItemDocumento.objects.create(documento=d, material=mat, cantidad=cant)
            docs.append(aprobar(d, usuario))
    toma.estado = "APLICADA"
    toma.save(update_fields=["estado"])
    return docs


# ------------------------------------------------------------------------------ activos fijos
@transaction.atomic
def depreciar(anio, mes, usuario=None):
    """Depreciación por línea recta del mes para todos los activos en uso."""
    if Depreciacion.objects.filter(anio=anio, mes=mes).exists():
        raise ErrorAlmacen(f"La depreciación de {anio}-{mes:02d} ya fue calculada.")
    fin = datetime.date(anio, mes, calendar.monthrange(anio, mes)[1])
    dep = Depreciacion.objects.create(anio=anio, mes=mes)
    por_grupo = defaultdict(lambda: CERO)
    for a in (Activo.objects.select_for_update().select_related("grupo")
              .exclude(estado="BAJA").filter(grupo__depreciable=True, fecha_inicio_uso__lte=fin)):
        pendiente = a.costo - a.valor_residual - a.depreciacion_acumulada
        valor = min(a.cuota_mensual, pendiente)
        if valor <= 0:
            continue
        DetalleDepreciacion.objects.create(depreciacion=dep, activo=a, valor=valor)
        Activo.objects.filter(pk=a.pk).update(depreciacion_acumulada=a.depreciacion_acumulada + valor)
        por_grupo[a.grupo] += valor
    lineas = []
    for g, v in por_grupo.items():
        lineas.append((g.cuenta_gasto or "COSTO_DEPRECIACION", v, 0, f"Depreciación {g.nombre}"))
        lineas.append((g.cuenta_depreciacion or "DEPRECIACION_ACUM", 0, v, f"Depreciación {g.nombre}"))
    dep.total = sum(por_grupo.values(), CERO)
    if lineas:
        dep.comprobante = registrar("DEPRECIACION", f"Depreciación {anio}-{mes:02d}", lineas, fecha=fin,
                                    usuario=usuario)
    dep.save()
    return dep


@transaction.atomic
def dar_baja(activo, fecha, acta, usuario=None, observacion=""):
    if activo.estado == "BAJA":
        raise ErrorAlmacen("El activo ya está dado de baja.")
    g = activo.grupo
    lineas = [(g.cuenta_activo, 0, activo.costo, f"Baja {activo.placa}")]
    if activo.depreciacion_acumulada:
        lineas.append((g.cuenta_depreciacion or "DEPRECIACION_ACUM", activo.depreciacion_acumulada, 0))
    if activo.valor_en_libros:
        lineas.append(("FALTANTES", activo.valor_en_libros, 0, f"Pérdida por baja {activo.placa}"))
    registrar("ALMACEN", f"Baja de activo {activo.placa} - acta {acta}", lineas, fecha=fecha, referencia=acta,
              usuario=usuario)
    activo.estado, activo.fecha_baja = "BAJA", fecha
    activo.save(update_fields=["estado", "fecha_baja"])
    MovimientoActivo.objects.create(activo=activo, tipo="BAJA", fecha=fecha, acta=acta, observacion=observacion,
                                    usuario=usuario)
