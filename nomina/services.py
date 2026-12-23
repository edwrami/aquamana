"""Liquidación de nómina (Código Sustantivo del Trabajo, Ley 100 de 1993, art. 383 y 387 E.T., Ley 2101 de 2021).

Todos los valores que cambian por ley (salario mínimo, auxilio de transporte, UVT, horas del mes, porcentajes de
aportes, factores de horas extras y recargos) son parámetros: vigencias fiscales y conceptos de nómina.
"""
import datetime
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from contabilidad.models import VigenciaFiscal
from contabilidad.services import registrar
from core.utils import redondear

from .models import ConceptoNomina, Empleado, LineaLiquidacion, Liquidacion, Novedad, PeriodoNomina

CERO = Decimal("0")

# codigo, nombre, tipo, salarial, factor(%)  — los automáticos los calcula el sistema
CONCEPTOS = [
    ("SALARIO", "Salario básico", "DEVENGO", True, 0, True),
    ("HORAS_ORD", "Horas ordinarias (pago por horas)", "DEVENGO", True, Decimal("1"), False),
    ("AUX_TRANSPORTE", "Auxilio de transporte", "DEVENGO", False, 0, True),
    ("HED", "Hora extra diurna", "DEVENGO", True, Decimal("1.25"), False),
    ("HEN", "Hora extra nocturna", "DEVENGO", True, Decimal("1.75"), False),
    ("HEDDF", "Hora extra diurna dominical/festiva", "DEVENGO", True, Decimal("2.05"), False),
    ("HENDF", "Hora extra nocturna dominical/festiva", "DEVENGO", True, Decimal("2.55"), False),
    ("RN", "Recargo nocturno", "DEVENGO", True, Decimal("0.35"), False),
    ("RDF", "Recargo dominical/festivo", "DEVENGO", True, Decimal("0.80"), False),
    ("BONIFICACION", "Bonificación salarial", "DEVENGO", True, 0, False),
    ("BONIF_NO_SAL", "Bonificación no salarial", "DEVENGO", False, 0, False),
    ("INCAPACIDAD", "Incapacidad (valor reconocido)", "DEVENGO", True, 0, False),
    ("VACACIONES", "Vacaciones disfrutadas", "DEVENGO", True, 0, False),
    ("LICENCIA_REM", "Licencia de maternidad o paternidad", "DEVENGO", True, 0, False),
    ("LIC_NO_REM", "Licencia no remunerada / suspensión (solo descuenta días)", "DEVENGO", False, 0, False),
    ("PRIMA", "Prima de servicios", "DEVENGO", False, 0, True),
    ("CESANTIAS", "Cesantías (consignación al fondo)", "DEVENGO", False, 0, True),
    ("INT_CESANTIAS", "Intereses sobre cesantías", "DEVENGO", False, 0, True),
    ("SALUD", "Aporte salud empleado", "DEDUCCION", False, Decimal("4"), True),
    ("PENSION", "Aporte pensión empleado", "DEDUCCION", False, Decimal("4"), True),
    ("FSP", "Fondo de solidaridad pensional", "DEDUCCION", False, Decimal("1"), True),
    ("RETEFUENTE", "Retención en la fuente (procedimiento 1)", "DEDUCCION", False, 0, True),
    ("LIBRANZA", "Libranza / préstamo", "DEDUCCION", False, 0, False),
    ("EMBARGO", "Embargo judicial", "DEDUCCION", False, 0, False),
    ("OTRA_DEDUCCION", "Otra deducción autorizada", "DEDUCCION", False, 0, False),
    ("SALUD_EMPR", "Salud empleador", "EMPLEADOR", False, Decimal("8.5"), True),
    ("PENSION_EMPR", "Pensión empleador", "EMPLEADOR", False, Decimal("12"), True),
    ("ARL", "Riesgos laborales (ARL)", "EMPLEADOR", False, 0, True),
    ("CAJA", "Caja de compensación familiar", "EMPLEADOR", False, Decimal("4"), True),
    ("ICBF", "ICBF", "EMPLEADOR", False, Decimal("3"), True),
    ("SENA", "SENA", "EMPLEADOR", False, Decimal("2"), True),
    ("PROV_PRIMA", "Provisión prima de servicios", "PROVISION", False, Decimal("8.33"), True),
    ("PROV_CESANTIAS", "Provisión cesantías", "PROVISION", False, Decimal("8.33"), True),
    ("PROV_INTERESES", "Provisión intereses de cesantías", "PROVISION", False, Decimal("1"), True),
    ("PROV_VACACIONES", "Provisión vacaciones", "PROVISION", False, Decimal("4.17"), True),
]
ARL = {1: Decimal("0.522"), 2: Decimal("1.044"), 3: Decimal("2.436"), 4: Decimal("4.35"), 5: Decimal("6.96")}
CREDITO = {"SALUD": "APORTES_SS", "PENSION": "APORTES_SS", "FSP": "APORTES_SS", "RETEFUENTE": "RETEFUENTE",
           "SALUD_EMPR": "APORTES_SS", "PENSION_EMPR": "APORTES_SS", "ARL": "APORTES_SS", "CAJA": "PARAFISCALES",
           "ICBF": "PARAFISCALES", "SENA": "PARAFISCALES"}


class ErrorNomina(Exception):
    pass


def cargar_conceptos():
    for cod, nombre, tipo, sal, factor, auto in CONCEPTOS:
        ConceptoNomina.objects.get_or_create(codigo=cod, defaults=dict(nombre=nombre, tipo=tipo, salarial=sal,
                                                                       factor=Decimal(factor), automatico=auto))


def _c(cod):
    return ConceptoNomina.objects.get(codigo=cod)


def _pct(valor, pct):
    return redondear(Decimal(valor) * Decimal(pct) / 100)


def fsp_pct(ibc, smmlv):
    """Fondo de solidaridad pensional (art. 27 Ley 100): 1% desde 4 SMMLV, +0,2 por cada SMMLV desde 16."""
    if not smmlv or ibc < 4 * smmlv:
        return CERO
    if ibc < 16 * smmlv:
        return Decimal("1")
    escalas = [(17, "1.2"), (18, "1.4"), (19, "1.6"), (20, "1.8")]
    for tope, pct in escalas:
        if ibc < tope * smmlv:
            return Decimal(pct)
    return Decimal("2")


TABLA_383 = [  # (desde UVT, hasta UVT, tarifa marginal %, impuesto fijo UVT)
    (Decimal(0), Decimal(95), Decimal(0), Decimal(0)),
    (Decimal(95), Decimal(150), Decimal(19), Decimal(0)),
    (Decimal(150), Decimal(360), Decimal(28), Decimal(10)),
    (Decimal(360), Decimal(640), Decimal(33), Decimal(69)),
    (Decimal(640), Decimal(945), Decimal(35), Decimal(162)),
    (Decimal(945), Decimal(2300), Decimal(37), Decimal(268)),
    (Decimal(2300), Decimal("1e12"), Decimal(39), Decimal(770)),
]


def retencion_salarios(ingresos_laborales, aportes_obligatorios, deducciones, uvt):
    """Procedimiento 1 (art. 383 y 388 E.T.): renta exenta del 25% con tope y límite global del 40% / 1.340 UVT."""
    if not uvt:
        return CERO
    neto = max(ingresos_laborales - aportes_obligatorios, CERO)
    exenta = min((neto - deducciones) * Decimal("0.25"), Decimal("790") / 12 * uvt)
    limite = min(neto * Decimal("0.40"), Decimal("1340") / 12 * uvt)
    beneficios = min(deducciones + max(exenta, CERO), limite)
    base_uvt = (neto - beneficios) / uvt
    for desde, hasta, tarifa, fijo in TABLA_383:
        if base_uvt <= hasta:
            impuesto_uvt = (base_uvt - desde) * tarifa / 100 + fijo if tarifa else CERO
            return (impuesto_uvt * uvt).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return CERO


@transaction.atomic
def rango_periodo(periodo):
    """Fechas inicial y final que cubre un periodo de nómina."""
    if periodo.periodicidad == "SEMANAL":
        fin = periodo.fecha_pago
        return fin - datetime.timedelta(days=6), fin
    inicio = datetime.date(periodo.anio, periodo.mes, 16 if periodo.quincena == 2 else 1)
    fin = datetime.date(periodo.anio, periodo.mes, 15) if periodo.quincena == 1 else \
        (datetime.date(periodo.anio + (periodo.mes == 12), periodo.mes % 12 + 1, 1) - datetime.timedelta(days=1))
    return inicio, fin


def liquidar_periodo(periodo, usuario=None):
    if periodo.estado not in ("ABIERTO", "LIQUIDADO"):
        raise ErrorNomina("El periodo ya fue contabilizado.")
    cargar_conceptos()
    vig = VigenciaFiscal.de(datetime.date(periodo.anio, periodo.mes, 1))
    if not vig or not vig.smmlv:
        raise ErrorNomina(f"Registre el salario mínimo y el auxilio de transporte de {periodo.anio} en "
                          "Contabilidad → Vigencias fiscales.")
    periodo.liquidaciones.all().delete()
    inicio, fin = rango_periodo(periodo)
    empleados = Empleado.objects.filter(activo=True, fecha_ingreso__lte=fin).exclude(fecha_retiro__lt=inicio)
    for emp in empleados.select_related("tercero"):
        _liquidar_empleado(periodo, emp, vig, inicio, fin)
    periodo.estado = "LIQUIDADO"
    periodo.save(update_fields=["estado"])
    return periodo.liquidaciones.count()


def _liquidar_empleado(periodo, emp, vig, inicio, fin):
    dias = Decimal(periodo.dias)
    if emp.fecha_ingreso > inicio:
        dias -= min(Decimal((emp.fecha_ingreso - inicio).days), dias)
    if emp.fecha_retiro and emp.fecha_retiro < fin:
        dias -= min(Decimal((fin - emp.fecha_retiro).days), dias)
    novedades = list(Novedad.objects.filter(periodo=periodo, empleado=emp).select_related("concepto"))
    dias -= sum((n.dias_no_laborados for n in novedades), CERO)
    dias = max(dias, CERO)
    lineas = []

    def add(cod, valor, cantidad=CERO, base=CERO):
        if valor:
            lineas.append((_c(cod), Decimal(cantidad), Decimal(base), redondear(valor)))

    salario_mes = emp.salario
    if not emp.pago_por_horas:
        add("SALARIO", salario_mes / 30 * dias, dias, salario_mes)
    if not emp.salario_integral and salario_mes <= 2 * vig.smmlv and emp.tipo_contrato != "APRENDIZ":
        add("AUX_TRANSPORTE", vig.auxilio_transporte / 30 * dias, dias, vig.auxilio_transporte)
    hora = emp.valor_hora if emp.pago_por_horas and emp.valor_hora else salario_mes / Decimal(vig.horas_mes or 220)
    for n in novedades:
        c = n.concepto
        if c.factor and n.cantidad and c.tipo == "DEVENGO":
            lineas.append((c, n.cantidad, redondear(hora), redondear(hora * c.factor * n.cantidad)))
        elif n.valor:
            lineas.append((c, n.cantidad, CERO, redondear(n.valor)))

    salariales = sum((v for c, _, _, v in lineas if c.tipo == "DEVENGO" and c.salarial), CERO)
    ibc = salariales * Decimal("0.7") if emp.salario_integral else salariales
    if dias and ibc < vig.smmlv * dias / 30:
        ibc = vig.smmlv * dias / 30  # el IBC no puede ser inferior al mínimo proporcional
    ibc = min(ibc, 25 * vig.smmlv)  # tope de 25 SMMLV
    ibc = redondear(ibc)

    # prestaciones que se pagan en el periodo (desde las provisiones)
    base_prest = salario_mes + (vig.auxilio_transporte if salario_mes <= 2 * vig.smmlv else CERO)
    if periodo.liquidar_prima and not emp.salario_integral:
        meses = Decimal(6)
        add("PRIMA", base_prest * meses * 30 / 360, meses * 30, base_prest)
    if periodo.liquidar_cesantias and not emp.salario_integral:
        ces = base_prest * 360 / 360
        add("CESANTIAS", ces, 360, base_prest)
        add("INT_CESANTIAS", ces * Decimal("0.12"), 360, ces)

    # deducciones del trabajador
    add("SALUD", _pct(ibc, _c("SALUD").factor), base=ibc)
    if not emp.pensionado and emp.tipo_contrato != "APRENDIZ":
        add("PENSION", _pct(ibc, _c("PENSION").factor), base=ibc)
        add("FSP", _pct(ibc, fsp_pct(ibc, vig.smmlv)), base=ibc)
    devengos_laborales = sum((v for c, _, _, v in lineas if c.tipo == "DEVENGO"), CERO) - \
        sum((v for c, _, _, v in lineas if c.codigo == "AUX_TRANSPORTE"), CERO)
    aportes = sum((v for c, _, _, v in lineas if c.codigo in ("SALUD", "PENSION", "FSP")), CERO)
    add("RETEFUENTE", retencion_salarios(devengos_laborales, aportes, emp.deducciones_retencion, vig.uvt),
        base=devengos_laborales)

    # aportes del empleador y provisiones (no afectan el neto)
    from core.models import Empresa
    exonerado = Empresa.get().exonerada_aportes and ibc < 10 * vig.smmlv * dias / 30  # art. 114-1 E.T.
    if not exonerado:
        add("SALUD_EMPR", _pct(ibc, _c("SALUD_EMPR").factor), base=ibc)
    if not emp.pensionado and emp.tipo_contrato != "APRENDIZ":
        add("PENSION_EMPR", _pct(ibc, _c("PENSION_EMPR").factor), base=ibc)
    add("ARL", _pct(ibc, ARL.get(emp.riesgo_arl, ARL[1])), base=ibc)
    if emp.tipo_contrato != "APRENDIZ":
        for cod in ("CAJA", "ICBF", "SENA"):
            if _c(cod).activo and not (exonerado and cod != "CAJA"):
                add(cod, _pct(ibc, _c(cod).factor), base=ibc)
    if not emp.salario_integral:
        prop = base_prest / 30 * dias
        for cod in ("PROV_PRIMA", "PROV_CESANTIAS", "PROV_INTERESES"):
            add(cod, _pct(prop, _c(cod).factor), base=redondear(prop))
        add("PROV_VACACIONES", _pct(salario_mes / 30 * dias, _c("PROV_VACACIONES").factor))

    dev = sum((v for c, _, _, v in lineas if c.tipo == "DEVENGO"), CERO)
    ded = sum((v for c, _, _, v in lineas if c.tipo == "DEDUCCION"), CERO)
    liq = Liquidacion.objects.create(
        periodo=periodo, empleado=emp, dias=dias, ibc=ibc, devengado=dev, deducido=ded, neto=dev - ded,
        aportes_empleador=sum((v for c, _, _, v in lineas if c.tipo == "EMPLEADOR"), CERO),
        provisiones=sum((v for c, _, _, v in lineas if c.tipo == "PROVISION"), CERO))
    LineaLiquidacion.objects.bulk_create([LineaLiquidacion(liquidacion=liq, concepto=c, cantidad=q, base=b, valor=v)
                                          for c, q, b, v in lineas])
    return liq


@transaction.atomic
def contabilizar(periodo, usuario=None):
    if periodo.estado != "LIQUIDADO":
        raise ErrorNomina("Liquide el periodo antes de contabilizar.")
    lineas = []
    for liq in periodo.liquidaciones.select_related("empleado"):
        emp = liq.empleado
        op = emp.area == "OPERATIVA"
        cc = emp.centro_costo
        for l in liq.lineas.select_related("concepto"):
            c, v = l.concepto, l.valor
            if c.tipo == "DEVENGO":
                pagado_de_provision = c.codigo in ("PRIMA", "CESANTIAS", "INT_CESANTIAS")
                deb = c.cuenta_debito or ("PRESTACIONES" if pagado_de_provision else
                                          "COSTO_PERSONAL" if op else "GASTO_PERSONAL")
                lineas.append((deb, v, 0, c.nombre, 0, None if pagado_de_provision else cc))
            elif c.tipo == "DEDUCCION":
                lineas.append((c.cuenta_credito or CREDITO.get(c.codigo, "OTROS_DESC_NOMINA"), 0, v, c.nombre))
            elif c.tipo == "EMPLEADOR":
                lineas.append((c.cuenta_debito or ("COSTO_APORTES" if op else "GASTO_APORTES"), v, 0, c.nombre, 0, cc))
                lineas.append((c.cuenta_credito or CREDITO.get(c.codigo, "PARAFISCALES"), 0, v, c.nombre))
            else:  # provisión
                lineas.append((c.cuenta_debito or ("COSTO_PRESTACIONES" if op else "GASTO_PRESTACIONES"), v, 0,
                               c.nombre, 0, cc))
                lineas.append((c.cuenta_credito or "PRESTACIONES", 0, v, c.nombre))
        lineas.append(("SALARIOS_POR_PAGAR", 0, liq.neto, f"Neto {emp.tercero.nombre}"))
    periodo.comprobante = registrar("NOMINA", f"{periodo}", lineas, fecha=periodo.fecha_pago, referencia=str(periodo),
                                    usuario=usuario)
    periodo.estado = "CONTABILIZADO"
    periodo.save(update_fields=["comprobante", "estado"])
    return periodo.comprobante


@transaction.atomic
def generar_pagos(periodo, usuario=None):
    """Crea una cuenta por pagar por empleado (neto) para pagarla desde Tesorería con comprobante de egreso."""
    from contabilidad.services import cuenta
    from tesoreria.models import CuentaPorPagar
    from tesoreria.services import causar_cxp

    if periodo.estado != "CONTABILIZADO":
        raise ErrorNomina("Contabilice el periodo antes de enviarlo a pago.")
    n = 0
    for liq in periodo.liquidaciones.select_related("empleado__tercero").filter(cuenta_por_pagar__isnull=True):
        if liq.neto <= 0:
            continue
        cxp = CuentaPorPagar(tipo="NOMINA", tercero=liq.empleado.tercero, fecha=periodo.fecha_pago,
                             vencimiento=periodo.fecha_pago, documento_soporte=str(periodo),
                             descripcion=f"Pago {periodo}", cuenta_debito=cuenta("SALARIOS_POR_PAGAR"),
                             subtotal=liq.neto, registro_presupuestal=periodo.registro_presupuestal)
        causar_cxp(cxp, usuario=usuario)
        liq.cuenta_por_pagar = cxp
        liq.save(update_fields=["cuenta_por_pagar"])
        n += 1
    periodo.estado = "PAGADO"
    periodo.save(update_fields=["estado"])
    return n


def resumen_aportes(periodo):
    """Planilla resumen de aportes por entidad (para elaborar la PILA en el operador de información)."""
    filas = defaultdict(lambda: defaultdict(lambda: CERO))
    for liq in periodo.liquidaciones.select_related("empleado"):
        e = liq.empleado
        for l in liq.lineas.select_related("concepto").filter(concepto__codigo__in=list(CREDITO)):
            entidad = {"SALUD": e.eps, "SALUD_EMPR": e.eps, "PENSION": e.afp, "PENSION_EMPR": e.afp, "FSP": e.afp,
                       "ARL": "ARL", "CAJA": e.caja, "ICBF": "ICBF", "SENA": "SENA"}.get(l.concepto.codigo)
            if entidad is None:
                continue
            filas[(l.concepto.codigo.replace("_EMPR", ""), entidad or "Sin entidad")]["valor"] += l.valor
    return sorted(((k[0], k[1], v["valor"]) for k, v in filas.items()), key=lambda x: (x[0], x[1]))



def _dias360(desde, hasta):
    """Días entre dos fechas con año comercial de 360 días (incluye ambos extremos)."""
    d1, d2 = min(desde.day, 30), min(hasta.day, 30)
    return max((hasta.year - desde.year) * 360 + (hasta.month - desde.month) * 30 + (d2 - d1) + 1, 0)


@transaction.atomic
def liquidar_retiro(emp, fecha_retiro, motivo, fecha_fin_pactada=None, usuario=None, registro_presupuestal=None):
    """Liquidación definitiva: cesantías, intereses, prima proporcional, vacaciones e indemnización (art. 64 CST)."""
    from contabilidad.services import cuenta
    from tesoreria.models import CuentaPorPagar
    from tesoreria.services import causar_cxp

    from .models import LiquidacionDefinitiva
    vig = VigenciaFiscal.de(fecha_retiro)
    if not vig or not vig.smmlv:
        raise ErrorNomina("Registre el salario mínimo de la vigencia.")
    sal = emp.salario
    aux = vig.auxilio_transporte if sal <= 2 * vig.smmlv and not emp.salario_integral else CERO
    base = sal + aux
    lineas = []
    if not emp.salario_integral:
        ini_anio = max(emp.fecha_ingreso, datetime.date(fecha_retiro.year, 1, 1))
        d_anio = _dias360(ini_anio, fecha_retiro)
        ces = redondear(base * d_anio / 360)
        lineas += [("Cesantías", d_anio, ces), ("Intereses sobre cesantías (12% anual)", d_anio,
                                                  redondear(ces * Decimal("0.12") * d_anio / 360))]
        ini_sem = max(emp.fecha_ingreso, datetime.date(fecha_retiro.year, 1 if fecha_retiro.month <= 6 else 7, 1))
        d_sem = _dias360(ini_sem, fecha_retiro)
        lineas.append(("Prima de servicios proporcional", d_sem, redondear(base * d_sem / 360)))
    d_total = _dias360(emp.fecha_ingreso, fecha_retiro)
    vac_dias = max(Decimal(d_total) * 15 / 360 - emp.dias_vacaciones_disfrutados, CERO)
    lineas.append(("Vacaciones pendientes (días hábiles)", float(round(vac_dias, 2)), redondear(sal / 30 * vac_dias)))
    if motivo == "SIN_JUSTA_CAUSA":
        dia = sal / 30
        if emp.tipo_contrato == "FIJO" and fecha_fin_pactada:
            dias_ind = Decimal((fecha_fin_pactada - fecha_retiro).days)
        elif emp.tipo_contrato == "OBRA":
            dias_ind = max(Decimal((fecha_fin_pactada - fecha_retiro).days) if fecha_fin_pactada else 0, Decimal(15))
        else:  # término indefinido, art. 64 CST (Ley 789 de 2002)
            anios = Decimal(d_total) / 360
            primero, siguientes = (30, 20) if sal < 10 * vig.smmlv else (20, 15)
            dias_ind = Decimal(primero) + max(anios - 1, 0) * siguientes
        lineas.append(("Indemnización por despido sin justa causa (art. 64 CST)", float(round(dias_ind, 2)),
                       redondear(dia * dias_ind)))
    total = sum((Decimal(v) for _, _, v in lineas), CERO)
    ld = LiquidacionDefinitiva.objects.create(empleado=emp, fecha_retiro=fecha_retiro, motivo=motivo,
                                              fecha_fin_pactada=fecha_fin_pactada, total=total,
                                              lineas=[{"concepto": c, "dias": float(d), "valor": float(v)}
                                                      for c, d, v in lineas])
    asiento = []
    for c, _, v in lineas:
        deb = "GASTO_PERSONAL" if "Indemnización" in c else "PRESTACIONES"
        asiento.append((deb, v, 0, c))
    asiento.append(("SALARIOS_POR_PAGAR", 0, total, "Liquidación definitiva"))
    ld.comprobante = registrar("NOMINA", f"Liquidación definitiva {emp.tercero.nombre}", asiento, fecha=fecha_retiro,
                               usuario=usuario, tercero_ref=emp.tercero)
    from presupuesto import services as ppto
    if total > 0 and (registro_presupuestal or not ppto.activo()):
        cxp = CuentaPorPagar(registro_presupuestal=registro_presupuestal,tipo="NOMINA", tercero=emp.tercero, fecha=fecha_retiro, vencimiento=fecha_retiro,
                             documento_soporte=f"LD-{ld.pk}", descripcion=f"Liquidación definitiva {emp.tercero.nombre}",
                             cuenta_debito=cuenta("SALARIOS_POR_PAGAR"), subtotal=total)
        causar_cxp(cxp, usuario=usuario)
        ld.cuenta_por_pagar = cxp
    ld.save()
    emp.fecha_retiro, emp.activo = fecha_retiro, False
    emp.save(update_fields=["fecha_retiro", "activo"])
    return ld
