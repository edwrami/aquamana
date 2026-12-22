"""Crea los documentos electrónicos automáticamente. Nunca bloquea la facturación: si falta configuración el
documento queda en estado ERROR con el motivo, para corregirlo y reenviarlo desde la bandeja."""
import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import ConfiguracionDIAN, DocumentoElectronico

log = logging.getLogger("siaa.dian")


def _seguro(tipo, construir, **origen):
    from . import servicios
    try:
        contenido = construir()
        return servicios.crear(tipo, contenido, **origen)
    except servicios.ErrorDIAN as e:
        return DocumentoElectronico.objects.create(tipo=tipo, contenido={}, estado="ERROR", mensajes=str(e), **origen)
    except Exception as e:  # noqa: BLE001
        log.exception("No se pudo crear el documento electrónico %s: %s", tipo, e)


@receiver(post_save, sender="facturacion.Factura")
def factura_guardada(sender, instance, created, raw=False, **kw):
    if raw or not ConfiguracionDIAN.get().activa:
        return
    from . import servicios
    cfg = ConfiguracionDIAN.get()
    principal = DocumentoElectronico.objects.filter(factura=instance, tipo__in=["DE_SPD", "FACTURA"]).first()
    if not principal and instance.comprobante_id and instance.estado != "ANULADA":
        _seguro(cfg.tipo_servicios, lambda: servicios.construir_servicios(instance), factura=instance)
    elif principal and instance.estado == "ANULADA" and not DocumentoElectronico.objects.filter(
            referencia=principal).exists():
        tipo = "NOTA_AJUSTE" if principal.tipo == "DE_SPD" else "NOTA_CREDITO"
        _seguro(tipo, lambda: {"motivo": instance.motivo_anulacion or "Anulación", "documento_referencia":
                               principal.numero, "cufe_referencia": principal.cufe,
                               **servicios.construir_servicios(instance)}, factura=instance, referencia=principal)


@receiver(post_save, sender="tesoreria.CuentaPorPagar")
def cxp_guardada(sender, instance, raw=False, **kw):
    cfg = ConfiguracionDIAN.get()
    if raw or not cfg.activa or not cfg.documento_soporte or not instance.comprobante_id:
        return
    t = instance.tercero
    if getattr(t, "obligado_facturar", True) or instance.tipo == "NOMINA":
        return
    if not DocumentoElectronico.objects.filter(cuenta_por_pagar=instance).exists():
        from . import servicios
        _seguro("DOC_SOPORTE", lambda: servicios.construir_doc_soporte(instance), cuenta_por_pagar=instance)


@receiver(post_save, sender="nomina.PeriodoNomina")
def nomina_contabilizada(sender, instance, raw=False, **kw):
    cfg = ConfiguracionDIAN.get()
    if raw or not cfg.activa or not cfg.nomina_electronica or instance.estado != "CONTABILIZADO":
        return
    from . import servicios
    for liq in instance.liquidaciones.select_related("empleado__tercero"):
        if not DocumentoElectronico.objects.filter(liquidacion_nomina=liq).exists():
            _seguro("NOMINA", lambda l=liq: servicios.construir_nomina(l), liquidacion_nomina=liq)
