"""Reglas de talento humano y su conexión con la nómina.

Valores según la ley colombiana (revíselos con el contador o el abogado laboral):
- Incapacidad por enfermedad general: días 1 y 2 a cargo del empleador; desde el día 3 la EPS (Decreto 2943 de
  2013). Se reconoce el 66,67 % del salario hasta el día 90 y el 50 % del día 91 en adelante (art. 227 CST), nunca
  menos del salario mínimo diario (Sentencia C-543 de 2007).
- Incapacidad laboral: 100 % a cargo de la ARL (Ley 776 de 2002).
- Licencias de maternidad (18 semanas) y paternidad (2 semanas): 100 %, las reconoce la EPS.
- Vacaciones: 15 días hábiles por año de servicio (art. 186 CST); los domingos y festivos del disfrute se pagan
  como salario.
"""
import datetime
from calendar import monthrange
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from core.utils import es_habil, festivos, redondear

CERO = Decimal("0")
DOS_TERCIOS = Decimal("0.6667")
MITAD = Decimal("0.5")

AFECTA_NOMINA = {"VACACIONES": "VACACIONES", "INC_GENERAL": "INCAPACIDAD", "INC_LABORAL": "INCAPACIDAD",
                 "LIC_MATERNIDAD": "LICENCIA_REM", "LIC_PATERNIDAD": "LICENCIA_REM",
                 "LIC_NO_REMUNERADA": "LIC_NO_REM", "SUSPENSION": "LIC_NO_REM", "AUSENCIA": "LIC_NO_REM"}
SIN_PAGO = {"LIC_NO_REMUNERADA", "SUSPENSION", "AUSENCIA"}


class ErrorTalento(Exception):
    pass


def _habil(d, sabado):
    """Lunes a viernes no festivos; también el sábado no festivo si la empresa trabaja ese día."""
    return es_habil(d) or (sabado and d.weekday() == 5 and d not in festivos(d.year))


def dias_habiles(desde, hasta, sabado=False):
    n, d = 0, desde
    while d <= hasta:
        if _habil(d, sabado):
            n += 1
        d += datetime.timedelta(days=1)
    return n


def _smmlv_dia(fecha):
    from contabilidad.models import VigenciaFiscal
    vig = VigenciaFiscal.de(fecha)
    return (vig.smmlv / 30) if vig and vig.smmlv else CERO


def valor_dia(ausencia, n, dia_salario, minimo_dia):
    """Valor reconocido por el día número n de la incapacidad o licencia (n empieza en 1)."""
    t = ausencia.tipo
    if t == "INC_GENERAL":
        v = dia_salario * (DOS_TERCIOS if n <= 90 else MITAD)
        return min(max(v, minimo_dia), dia_salario) if minimo_dia else v
    if t in ("INC_LABORAL", "LIC_MATERNIDAD", "LIC_PATERNIDAD", "VACACIONES"):
        return dia_salario
    return CERO


def a_cargo_empleador(ausencia, n):
    if ausencia.tipo == "INC_GENERAL":
        return n <= 2 and not ausencia.es_prorroga
    return ausencia.tipo == "VACACIONES"


def calcular_ausencia(a):
    """Días calendario, días hábiles y quién paga. Se ejecuta al guardar."""
    if not a.fecha_inicio or not a.fecha_fin:
        return
    a.dias = Decimal((a.fecha_fin - a.fecha_inicio).days + 1)
    a.dias_habiles = Decimal(dias_habiles(a.fecha_inicio, a.fecha_fin, a.sabado_habil))
    a.valor_empleador = a.valor_entidad = CERO
    if not a.empleado_id:
        return
    dia_sal = a.empleado.salario / 30
    if a.tipo == "VACACIONES":
        a.valor_empleador = redondear(dia_sal * a.dias_habiles)
        return
    if a.tipo not in ("INC_GENERAL", "INC_LABORAL", "LIC_MATERNIDAD", "LIC_PATERNIDAD"):
        return
    minimo = _smmlv_dia(a.fecha_inicio)
    emp_v = ent_v = CERO
    for i in range(int(a.dias)):
        n = a.dias_previos + i + 1
        v = valor_dia(a, n, dia_sal, minimo)
        if a_cargo_empleador(a, n):
            emp_v += v
        else:
            ent_v += v
    a.valor_empleador, a.valor_entidad = redondear(emp_v), redondear(ent_v)


def dias_comerciales(desde, hasta):
    """Días del rango con mes de 30 días: el 31 no cuenta y el último día de febrero completa hasta 30."""
    out, d = [], desde
    while d <= hasta:
        if d.day != 31:
            ultimo = monthrange(d.year, d.month)[1]
            repetir = 30 - ultimo + 1 if d.day == ultimo and ultimo < 30 else 1
            out += [d] * repetir
        d += datetime.timedelta(days=1)
    return out


def solapada(ausencia):
    from .models import Ausencia
    return (Ausencia.objects.filter(empleado_id=ausencia.empleado_id, fecha_inicio__lte=ausencia.fecha_fin,
                                    fecha_fin__gte=ausencia.fecha_inicio)
            .exclude(estado="RECHAZADA").exclude(pk=ausencia.pk).first())


def aprobar(ausencia, usuario, aprobar=True):
    if ausencia.estado != "SOLICITADA":
        raise ErrorTalento("Solo se aprueban o rechazan solicitudes pendientes.")
    ausencia.estado = "APROBADA" if aprobar else "RECHAZADA"
    ausencia.aprobada_por = usuario
    ausencia.save(update_fields=["estado", "aprobada_por"])


@transaction.atomic
def enviar_a_nomina(ausencia, periodo):
    """Crea la novedad del periodo de nómina con los días de la ausencia que caen dentro del periodo."""
    from nomina.models import ConceptoNomina, Novedad
    from nomina.services import cargar_conceptos, rango_periodo

    if ausencia.estado not in ("APROBADA", "EN_NOMINA"):
        raise ErrorTalento("Primero apruebe la solicitud.")
    codigo = AFECTA_NOMINA.get(ausencia.tipo)
    if not codigo:
        raise ErrorTalento("Esta licencia se paga como salario normal: no necesita novedad de nómina.")
    if periodo.estado not in ("ABIERTO", "LIQUIDADO"):
        raise ErrorTalento("El periodo de nómina ya fue contabilizado: escoja un periodo abierto.")
    if ausencia.novedades.filter(periodo=periodo).exists():
        raise ErrorTalento("Esta ausencia ya se registró en ese periodo.")
    inicio, fin = rango_periodo(periodo)
    desde, hasta = max(inicio, ausencia.fecha_inicio), min(fin, ausencia.fecha_fin)
    if desde > hasta:
        raise ErrorTalento(f"La ausencia ({ausencia.fecha_inicio:%d/%m/%Y} a {ausencia.fecha_fin:%d/%m/%Y}) no cae "
                           f"dentro del periodo {periodo} ({inicio:%d/%m/%Y} a {fin:%d/%m/%Y}).")
    cargar_conceptos()
    concepto = ConceptoNomina.objects.get(codigo=codigo)
    emp = ausencia.empleado
    dia_sal = emp.salario / 30
    if ausencia.tipo == "VACACIONES":
        habiles = Decimal(dias_habiles(desde, hasta, ausencia.sabado_habil))
        cantidad, descuento, valor = habiles, habiles, redondear(dia_sal * habiles)
        emp.dias_vacaciones_disfrutados += habiles
        emp.save(update_fields=["dias_vacaciones_disfrutados"])
    else:
        dias = dias_comerciales(desde, hasta)
        minimo = _smmlv_dia(desde)
        valor = CERO
        if ausencia.tipo not in SIN_PAGO:
            for d in dias:
                n = ausencia.dias_previos + (d - ausencia.fecha_inicio).days + 1
                valor += valor_dia(ausencia, n, dia_sal, minimo)
        cantidad = descuento = Decimal(len(dias))
        valor = redondear(valor)
    nov = Novedad.objects.create(periodo=periodo, empleado=emp, concepto=concepto, cantidad=cantidad, valor=valor,
                                 dias_no_laborados=descuento,
                                 observacion=f"{ausencia.get_tipo_display()} {desde:%d/%m} a {hasta:%d/%m/%Y}"[:200])
    ausencia.novedades.add(nov)
    if ausencia.fecha_fin <= fin:
        ausencia.estado = "EN_NOMINA"
        ausencia.save(update_fields=["estado"])
    return nov


def _dias360(desde, hasta):
    from nomina.services import _dias360 as d360
    return d360(desde, hasta)


def libro_vacaciones(emp, fecha=None):
    fecha = fecha or timezone.localdate()
    corte = min(fecha, emp.fecha_retiro) if emp.fecha_retiro else fecha
    trabajados = _dias360(emp.fecha_ingreso, corte) if corte >= emp.fecha_ingreso else 0
    causados = (Decimal(trabajados) * 15 / 360).quantize(Decimal("0.01"))
    disfrutados = emp.dias_vacaciones_disfrutados
    programados = sum((a.dias_habiles for a in emp.ausencias.filter(tipo="VACACIONES",
                                                                    estado__in=("SOLICITADA", "APROBADA"))), CERO)
    pendientes = causados - disfrutados
    return {"empleado": emp, "dias_trabajados": trabajados, "periodos": trabajados // 360, "causados": causados,
            "disfrutados": disfrutados, "programados": programados, "pendientes": pendientes,
            "valor_pendiente": redondear(emp.salario / 30 * max(pendientes, CERO))}


def ventana_dotacion(fecha):
    """Entregas de dotación del art. 230 CST: 30 de abril, 31 de agosto y 20 de diciembre."""
    a = fecha.year
    if fecha <= datetime.date(a, 4, 30):
        return datetime.date(a, 1, 1), datetime.date(a, 4, 30)
    if fecha <= datetime.date(a, 8, 31):
        return datetime.date(a, 5, 1), datetime.date(a, 8, 31)
    return datetime.date(a, 9, 1), datetime.date(a, 12, 20)


def pendientes_dotacion(fecha=None):
    """Empleados con derecho a dotación (hasta 2 SMMLV y 3 meses de servicio) sin entrega en la ventana actual."""
    from contabilidad.models import VigenciaFiscal
    from nomina.models import Empleado
    fecha = fecha or timezone.localdate()
    vig = VigenciaFiscal.de(fecha)
    if not vig or not vig.smmlv:
        return [], ventana_dotacion(fecha)
    ini, fin = ventana_dotacion(fecha)
    tres_meses = fecha - datetime.timedelta(days=90)
    qs = (Empleado.objects.filter(activo=True, salario__lte=2 * vig.smmlv, fecha_ingreso__lte=tres_meses)
          .exclude(dotaciones__tipo="DOTACION", dotaciones__fecha__range=(ini, fin)).select_related("tercero"))
    return list(qs), (ini, fin)


def alertas(fecha=None, empleados=None):
    from nomina.models import Empleado

    from .models import Ausencia, Contrato, DocumentoEmpleado, EventoSST, ExamenMedico, ProcesoDisciplinario
    hoy = fecha or timezone.localdate()
    activos = empleados if empleados is not None else Empleado.objects.filter(activo=True)
    ids = list(activos.values_list("pk", flat=True))
    en = {"empleado_id__in": ids}
    res = {}
    res["contratos"] = list(Contrato.objects.filter(estado="VIGENTE", fecha_fin__isnull=False,
                                                    fecha_fin__lte=hoy + datetime.timedelta(days=45), **en)
                            .select_related("empleado__tercero").order_by("fecha_fin"))
    res["prueba"] = [c for c in Contrato.objects.filter(estado="VIGENTE", periodo_prueba_dias__gt=0, **en)
                     .select_related("empleado__tercero")
                     if c.fin_periodo_prueba and hoy <= c.fin_periodo_prueba <= hoy + datetime.timedelta(days=15)]
    res["documentos"] = list(DocumentoEmpleado.objects.filter(fecha_vencimiento__lte=hoy + datetime.timedelta(days=30),
                                                              **en).select_related("empleado__tercero")
                             .order_by("fecha_vencimiento"))
    ultimos = {}
    for x in ExamenMedico.objects.filter(**en).select_related("empleado__tercero").order_by("fecha", "pk"):
        ultimos[x.empleado_id] = x  # queda el examen más reciente de cada empleado
    res["examenes"] = sorted((x for x in ultimos.values()
                              if x.proximo and x.proximo <= hoy + datetime.timedelta(days=30)),
                             key=lambda x: x.proximo)
    res["sin_examen_ingreso"] = list(activos.exclude(examenes__tipo="INGRESO").select_related("tercero"))
    eventos = EventoSST.objects.filter(**en).select_related("empleado__tercero")
    res["sst_reporte"] = list(eventos.filter(tipo="ACCIDENTE", fecha_reporte_arl__isnull=True))
    res["sst_investigacion"] = list(eventos.filter(tipo__in=("ACCIDENTE", "ENFERMEDAD"),
                                                   fecha_investigacion__isnull=True))
    res["por_aprobar"] = list(Ausencia.objects.filter(estado="SOLICITADA", **en).select_related("empleado__tercero"))
    res["sin_nomina"] = list(Ausencia.objects.filter(estado="APROBADA", tipo__in=list(AFECTA_NOMINA),
                                                     fecha_inicio__lte=hoy, **en).select_related("empleado__tercero"))
    res["recobros"] = list(Ausencia.objects.filter(valor_entidad__gt=0, recobrado=False,
                                                   estado__in=("APROBADA", "EN_NOMINA"), **en)
                           .select_related("empleado__tercero"))
    res["vacaciones"] = [v for v in (libro_vacaciones(e, hoy) for e in activos.select_related("tercero"))
                         if v["pendientes"] >= 30]
    res["cumpleanos"] = sorted([e for e in activos.select_related("tercero", "hoja_vida")
                                if getattr(e, "hoja_vida", None) and e.hoja_vida.fecha_nacimiento
                                and e.hoja_vida.fecha_nacimiento.month == hoy.month],
                               key=lambda e: e.hoja_vida.fecha_nacimiento.day)
    res["procesos"] = list(ProcesoDisciplinario.objects.exclude(estado__in=("ARCHIVADO", "SANCIONADO"))
                           .filter(**en).select_related("empleado__tercero"))
    dot, ventana = pendientes_dotacion(hoy)
    permitidos = set(ids)
    res["dotacion"] = [e for e in dot if e.pk in permitidos]
    res["ventana_dotacion"] = ventana
    return res


def indicadores(fecha=None, empleados=None):
    from nomina.models import Empleado

    from .models import Actividad, Ausencia, Cargo, EventoSST
    hoy = fecha or timezone.localdate()
    activos = empleados if empleados is not None else Empleado.objects.filter(activo=True)
    n = activos.count()
    ini_mes = hoy.replace(day=1)
    fin_mes = hoy.replace(day=monthrange(hoy.year, hoy.month)[1])
    dias_ausencia = 0
    for a in Ausencia.objects.filter(empleado__in=activos, fecha_inicio__lte=fin_mes, fecha_fin__gte=ini_mes,
                                     tipo__in=("INC_GENERAL", "INC_LABORAL", "LIC_NO_REMUNERADA", "AUSENCIA",
                                               "SUSPENSION")).exclude(estado="RECHAZADA"):
        dias_ausencia += (min(a.fecha_fin, fin_mes) - max(a.fecha_inicio, ini_mes)).days + 1
    planta = Cargo.objects.filter(activo=True)
    plazas = sum(c.plazas for c in planta)
    anio = hoy.year
    return {
        "empleados": n,
        "por_area": {k: activos.filter(area=k).count() for k, _ in Empleado.AREAS},
        "por_contrato": [(v, activos.filter(tipo_contrato=k).count()) for k, v in Empleado.CONTRATOS
                         if activos.filter(tipo_contrato=k).exists()],
        "ausentismo": round(dias_ausencia * 100 / (n * 30), 2) if n else 0,
        "dias_ausencia": dias_ausencia,
        "accidentes_anio": EventoSST.objects.filter(tipo="ACCIDENTE", fecha__year=anio,
                                                    empleado__in=activos).count(),
        "dias_perdidos_anio": sum(EventoSST.objects.filter(fecha__year=anio, empleado__in=activos)
                                  .values_list("dias_incapacidad", flat=True)),
        "horas_capacitacion": sum((a.horas * a.participaciones.filter(asistio=True).count()
                                   for a in Actividad.objects.filter(fecha__year=anio, estado="REALIZADA")), CERO),
        "plazas": plazas,
        "vacantes": sum(c.vacantes for c in planta),
        "nomina_mensual": sum(activos.values_list("salario", flat=True), CERO),
    }
