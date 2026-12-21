from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from core.models import Empresa

from .models import OrdenTrabajo


class ErrorOperacion(Exception):
    pass


def solicitar_reconexion_si_aplica(suscriptor, usuario=None):
    """Crea la orden de reconexión cuando un suscriptor suspendido queda sin deuda vencida."""
    if suscriptor.estado not in ("SUSPENDIDO", "CORTADO"):
        return None
    if suscriptor.deuda_vencida > 0:
        return None
    if suscriptor.ordenes.filter(tipo__in=["RECONEXION", "REINSTALACION"],
                                 estado__in=OrdenTrabajo.ABIERTAS).exists():
        return None
    tipo = "RECONEXION" if suscriptor.estado == "SUSPENDIDO" else "REINSTALACION"
    return OrdenTrabajo.objects.create(
        tipo=tipo, suscriptor=suscriptor, prioridad="ALTA", creada_por=usuario,
        descripcion="Generada automáticamente: el suscriptor se puso al día con sus obligaciones.",
        valor_cobro=Empresa.get().valor_reconexion)


def generar_suspensiones(suscriptores, usuario=None):
    n = 0
    for s in suscriptores:
        if s.estado != "ACTIVO":
            continue
        if s.ordenes.filter(tipo="SUSPENSION", estado__in=OrdenTrabajo.ABIERTAS).exists():
            continue
        OrdenTrabajo.objects.create(tipo="SUSPENSION", suscriptor=s, prioridad="MEDIA", creada_por=usuario,
                                    descripcion=f"Suspensión por mora. Deuda vencida: {s.deuda_vencida:,.0f}")
        n += 1
    return n


@transaction.atomic
def ejecutar_orden(orden, informe, fecha=None, valor_cobro=None, medidor=None, lectura_inicial=None, usuario=None):
    from facturacion.models import CargoAdicional
    from suscriptores.models import Medidor, Suscriptor

    if orden.estado in ("EJECUTADA", "CANCELADA"):
        raise ErrorOperacion("La orden ya fue cerrada.")
    s = orden.suscriptor
    fecha = fecha or timezone.now()
    tipo = orden.tipo

    if tipo in ("SUSPENSION", "CORTE", "RECONEXION", "REINSTALACION", "INSTALACION_MEDIDOR",
                "CAMBIO_MEDIDOR") and not s:
        raise ErrorOperacion("Esta orden requiere un suscriptor.")
    if tipo == "SUSPENSION":
        s.estado = Suscriptor.SUSPENDIDO
    elif tipo == "CORTE":
        s.estado = Suscriptor.CORTADO
    elif tipo in ("RECONEXION", "REINSTALACION"):
        s.estado = Suscriptor.ACTIVO
    elif tipo in ("INSTALACION_MEDIDOR", "CAMBIO_MEDIDOR"):
        if not medidor:
            raise ErrorOperacion("Seleccione el medidor instalado.")
        for viejo in s.medidores.filter(estado=Medidor.INSTALADO).exclude(pk=medidor.pk):
            viejo.estado = Medidor.RETIRADO
            viejo.fecha_retiro = timezone.localdate()
            viejo.save()
        medidor.suscriptor = s
        medidor.estado = Medidor.INSTALADO
        medidor.fecha_instalacion = timezone.localtime(fecha).date() if hasattr(fecha, "tzinfo") else fecha
        if lectura_inicial is not None:
            medidor.lectura_inicial = lectura_inicial
        medidor.save()
        orden.medidor_instalado = medidor
    if s:
        s.save()

    orden.valor_cobro = Decimal(valor_cobro) if valor_cobro is not None else orden.valor_cobro
    if orden.valor_cobro > 0 and s:
        CargoAdicional.objects.create(suscriptor=s, concepto=f"{orden.get_tipo_display()} ({orden.numero})",
                                      valor=orden.valor_cobro, orden=orden, creado_por=usuario)
    orden.estado = "EJECUTADA"
    orden.fecha_ejecucion = fecha
    orden.observaciones_ejecucion = informe
    orden.save()
    return orden
