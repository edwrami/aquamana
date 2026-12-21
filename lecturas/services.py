from django.db.models import Q

from core.models import Empresa


def _anteriores(suscriptor, periodo):
    from .models import Lectura
    return (Lectura.objects.filter(suscriptor=suscriptor)
            .filter(Q(periodo__anio__lt=periodo.anio) | Q(periodo__anio=periodo.anio, periodo__mes__lt=periodo.mes))
            .order_by("-periodo__anio", "-periodo__mes"))


def lectura_anterior(suscriptor, periodo):
    ultima = _anteriores(suscriptor, periodo).first()
    medidor = suscriptor.medidor_activo
    # Si el medidor cambió después de la última lectura, se parte de la lectura inicial del nuevo.
    if ultima and (medidor is None or ultima.medidor_id in (None, medidor.pk)):
        return ultima.lectura_actual if ultima.lectura_actual is not None else (ultima.lectura_anterior or 0)
    return medidor.lectura_inicial if medidor else 0


def consumo_promedio(suscriptor, periodo, meses=None):
    meses = meses or Empresa.get().meses_promedio
    valores = list(_anteriores(suscriptor, periodo).values_list("consumo_facturado", flat=True)[:meses])
    return round(sum(valores) / len(valores)) if valores else 0


def calcular_lectura(lectura):
    """Calcula consumo, promedio, consumo a facturar y bandera de crítica."""
    empresa = Empresa.get()
    s = lectura.suscriptor
    if lectura.medidor_id is None:
        lectura.medidor = s.medidor_activo
    if lectura.lectura_anterior is None:
        lectura.lectura_anterior = lectura_anterior(s, lectura.periodo)
    lectura.promedio = consumo_promedio(s, lectura.periodo, empresa.meses_promedio)
    critica = False

    if lectura.novedad in lectura.NOVEDADES_SIN_LECTURA or lectura.lectura_actual is None:
        lectura.consumo = 0
        lectura.consumo_facturado = lectura.promedio
        lectura.tipo_consumo = "PROMEDIO"
    else:
        lectura.consumo = lectura.lectura_actual - lectura.lectura_anterior
        if lectura.consumo < 0:
            # Lectura menor a la anterior: posible error de digitación o medidor reiniciado.
            critica = True
            lectura.consumo_facturado = lectura.promedio
            lectura.tipo_consumo = "PROMEDIO"
        else:
            lectura.consumo_facturado = lectura.consumo
            lectura.tipo_consumo = "LEIDO"
            if lectura.promedio > 0:
                desviacion = abs(lectura.consumo - lectura.promedio) * 100 / lectura.promedio
                critica = desviacion > float(empresa.desviacion_critica_pct)
    if lectura.novedad in ("FUGA", "FRAUDE"):
        critica = True
    if not lectura.critica_revisada:
        lectura.requiere_critica = critica
