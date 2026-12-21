from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Case, Count, DecimalField, Q, Sum, When
from django.utils import timezone

from contabilidad import services as conta
from core.models import Consecutivo, Empresa
from core.utils import redondear

from .models import AcuerdoPago, CuotaAcuerdo

CERO = Decimal("0")


class ErrorCartera(Exception):
    pass


def amortizacion(capital, cuotas, tasa_pct):
    """Tabla de amortización (sistema francés). Devuelve [(n, capital, interes, valor, saldo)]."""
    capital = Decimal(capital)
    i = Decimal(tasa_pct) / 100
    if i > 0:
        cuota = capital * i / (1 - (1 + i) ** -cuotas)
    else:
        cuota = capital / cuotas
    cuota = redondear(cuota)
    saldo = capital
    tabla = []
    for n in range(1, cuotas + 1):
        interes = redondear(saldo * i)
        abono = cuota - interes
        if n == cuotas:
            abono = saldo
        saldo -= abono
        tabla.append((n, abono, interes, abono + interes, saldo))
    return tabla


@transaction.atomic
def crear_acuerdo(suscriptor, numero_cuotas, tasa, cuota_inicial=CERO, punto=None, medio="EFECTIVO",
                  usuario=None, observaciones=""):
    from facturacion.models import Factura
    from recaudo.services import registrar_pago

    deuda = suscriptor.deuda_total
    if deuda <= 0:
        raise ErrorCartera("El suscriptor no tiene deuda pendiente.")
    cuota_inicial = Decimal(cuota_inicial or 0)
    if cuota_inicial >= deuda:
        raise ErrorCartera("La cuota inicial cubre toda la deuda; registre un pago normal.")
    if numero_cuotas < 1:
        raise ErrorCartera("El número de cuotas debe ser al menos 1.")
    if cuota_inicial > 0:
        if not punto:
            raise ErrorCartera("Indique el punto de recaudo para la cuota inicial.")
        registrar_pago(suscriptor, cuota_inicial, punto, medio, usuario=usuario,
                       observacion="Cuota inicial acuerdo de pago")

    facturas = list(Factura.objects.select_for_update().filter(
        suscriptor=suscriptor, saldo__gt=0, estado__in=[Factura.PENDIENTE, Factura.PARCIAL]))
    financiado = sum((f.saldo for f in facturas), CERO)
    tabla = amortizacion(financiado, numero_cuotas, tasa)
    acuerdo = AcuerdoPago.objects.create(
        numero=Consecutivo.siguiente("ACUERDO", "AP", 6), suscriptor=suscriptor, deuda_total=deuda,
        cuota_inicial=cuota_inicial, valor_financiado=financiado, numero_cuotas=numero_cuotas, tasa_interes=tasa,
        valor_cuota=tabla[0][3], observaciones=observaciones, creado_por=usuario)
    acuerdo.facturas.set(facturas)
    for f in facturas:
        f.saldo = CERO
        f.estado = Factura.FINANCIADA
        f.save(update_fields=["saldo", "estado"])
    CuotaAcuerdo.objects.bulk_create([
        CuotaAcuerdo(acuerdo=acuerdo, numero=n, capital=c, interes=i, valor=v, saldo_capital=s)
        for n, c, i, v, s in tabla])
    acuerdo.comprobante = conta.registrar(
        "FINANCIACION", f"Acuerdo de pago {acuerdo.numero}", [("FINANCIACIONES", financiado, 0),
                                                              ("CXC", 0, financiado)],
        referencia=acuerdo.numero, usuario=usuario, tercero=str(suscriptor))
    acuerdo.save()

    from operaciones.services import solicitar_reconexion_si_aplica
    solicitar_reconexion_si_aplica(suscriptor, usuario)
    return acuerdo


def morosos(minimo=None):
    from suscriptores.models import Suscriptor
    minimo = minimo or Empresa.get().facturas_para_suspension
    hoy = timezone.localdate()
    filtro = Q(facturas__estado__in=["PENDIENTE", "PARCIAL"], facturas__saldo__gt=0,
               facturas__fecha_vencimiento__lt=hoy)
    return (Suscriptor.objects.annotate(vencidas=Count("facturas", filter=filtro),
                                        deuda=Sum("facturas__saldo", filter=filtro))
            .filter(vencidas__gte=minimo).select_related("ruta", "barrio").order_by("-deuda"))


def cartera_por_edades():
    from facturacion.models import Factura
    hoy = timezone.localdate()
    dias = lambda n: hoy - timedelta(days=n)  # noqa: E731

    def rango(**cond):
        return Sum(Case(When(then="saldo", **cond), default=CERO, output_field=DecimalField()))

    return (Factura.objects.filter(estado__in=["PENDIENTE", "PARCIAL"], saldo__gt=0)
            .values("suscriptor_id", "suscriptor__codigo", "suscriptor__nombre", "suscriptor__estado")
            .annotate(corriente=rango(fecha_vencimiento__gte=hoy),
                      d30=rango(fecha_vencimiento__lt=hoy, fecha_vencimiento__gte=dias(30)),
                      d60=rango(fecha_vencimiento__lt=dias(30), fecha_vencimiento__gte=dias(60)),
                      d90=rango(fecha_vencimiento__lt=dias(60), fecha_vencimiento__gte=dias(90)),
                      mas90=rango(fecha_vencimiento__lt=dias(90)),
                      total=Sum("saldo"))
            .order_by("-total"))
