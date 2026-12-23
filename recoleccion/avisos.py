"""Avisos automáticos a la app de los usuarios: factura nueva y respuesta de una PQR."""
from django.db import transaction
from django.db.models.signals import post_save, pre_save

from core.utils import moneda


def _usuarios_de(suscriptor_id):
    from .models import PerfilRecoleccion
    return list(PerfilRecoleccion.objects.filter(suscriptores__id=suscriptor_id, usuario__is_active=True)
                .values_list("usuario_id", flat=True))


def factura_creada(sender, instance, created, **kwargs):
    if not created or instance.estado == "ANULADA":
        return
    ids = _usuarios_de(instance.suscriptor_id)
    if ids:
        from . import push
        transaction.on_commit(lambda: push.avisar_usuarios(
            ids, "FACTURA", f"Su factura de {instance.periodo.nombre} está lista",
            f"Cuenta {instance.suscriptor.codigo}: {moneda(instance.total_pagar)}. "
            f"Pago oportuno hasta el {instance.fecha_vencimiento:%d/%m/%Y}.",
            f"/recoleccion/mi-cuenta/factura/{instance.pk}/"))


def pqr_antes(sender, instance, **kwargs):
    instance._estado_anterior = (sender.objects.filter(pk=instance.pk).values_list("estado", flat=True).first()
                                 if instance.pk else None)


def pqr_guardada(sender, instance, created, **kwargs):
    if created or instance.estado not in ("RESPONDIDA", "CERRADA"):
        return
    if getattr(instance, "_estado_anterior", None) in ("RESPONDIDA", "CERRADA"):
        return
    ids = _usuarios_de(instance.suscriptor_id) if instance.suscriptor_id else []
    try:
        sol = instance.solicitud_app
    except Exception:  # noqa: BLE001
        sol = None
    if sol:
        ids.append(sol.usuario_id)
    if ids:
        from . import push
        radicado, pk = instance.radicado, instance.pk
        transaction.on_commit(lambda: push.avisar_usuarios(
            ids, "PQR", f"Su solicitud {radicado} fue respondida", "Abra la app para ver la respuesta.",
            f"/recoleccion/pqrs/{pk}/"))


def conectar():
    from facturacion.models import Factura
    from pqr.models import PQR
    post_save.connect(factura_creada, sender=Factura, dispatch_uid="recoleccion_factura")
    pre_save.connect(pqr_antes, sender=PQR, dispatch_uid="recoleccion_pqr_antes")
    post_save.connect(pqr_guardada, sender=PQR, dispatch_uid="recoleccion_pqr")

