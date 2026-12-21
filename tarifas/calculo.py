"""Motor de liquidación del consumo (independiente de la base de datos de facturas)."""
from decimal import Decimal

from core.utils import redondear

TIPOS = {
    "acueducto": ("CF_ACU", "BAS_ACU", "COM_ACU", "SUN_ACU"),
    "alcantarillado": ("CF_ALC", "BAS_ALC", "COM_ALC", "SUN_ALC"),
}


def rangos(consumo, empresa):
    consumo = max(int(consumo or 0), 0)
    lim_b = empresa.consumo_basico_m3
    lim_c = max(empresa.consumo_complementario_m3, lim_b)
    basico = min(consumo, lim_b)
    complementario = min(max(consumo - lim_b, 0), lim_c - lim_b)
    suntuario = max(consumo - lim_c, 0)
    return basico, complementario, suntuario


def _linea(tipo, concepto, cantidad, unitario, valor=None):
    valor = redondear(Decimal(cantidad) * Decimal(unitario) if valor is None else valor)
    return {"tipo": tipo, "concepto": concepto, "cantidad": Decimal(cantidad),
            "valor_unitario": Decimal(unitario), "valor": valor}


def liquidar(tarifa, consumo, empresa, acueducto=True, alcantarillado=True):
    """Devuelve la lista de conceptos (dicts) para un consumo en m³.

    - Subsidio: se aplica sobre cargo fijo + consumo básico.
    - Contribución: se aplica sobre cargo fijo + todo el consumo.
    - Suntuario: valor m³ con recargo configurable.
    """
    basico, complementario, suntuario = rangos(consumo, empresa)
    factor_sun = 1 + Decimal(empresa.recargo_suntuario_pct) / 100
    pct = Decimal(tarifa.porcentaje)
    lineas = []
    servicios = []
    if acueducto:
        servicios.append(("acueducto", "Acueducto", tarifa.cf_acueducto, tarifa.m3_acueducto))
    if alcantarillado:
        servicios.append(("alcantarillado", "Alcantarillado", tarifa.cf_alcantarillado, tarifa.m3_alcantarillado))

    for clave, nombre, cf, m3 in servicios:
        t_cf, t_bas, t_com, t_sun = TIPOS[clave]
        l_cf = _linea(t_cf, f"Cargo fijo {nombre.lower()}", 1, cf)
        l_bas = _linea(t_bas, f"Consumo básico {nombre.lower()}", basico, m3)
        lineas += [l_cf, l_bas]
        total_servicio = l_cf["valor"] + l_bas["valor"]
        if complementario:
            l = _linea(t_com, f"Consumo complementario {nombre.lower()}", complementario, m3)
            lineas.append(l)
            total_servicio += l["valor"]
        if suntuario:
            l = _linea(t_sun, f"Consumo suntuario {nombre.lower()}", suntuario, Decimal(m3) * factor_sun)
            lineas.append(l)
            total_servicio += l["valor"]
        if pct < 0:
            base = l_cf["valor"] + l_bas["valor"]
            lineas.append(_linea("SUBSIDIO", f"Subsidio {nombre.lower()} ({abs(pct)}%)", 1, 0,
                                 valor=base * pct / 100))
        elif pct > 0:
            lineas.append(_linea("CONTRIBUCION", f"Contribución solidaridad {nombre.lower()} ({pct}%)", 1, 0,
                                 valor=total_servicio * pct / 100))
    return lineas
