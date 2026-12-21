from decimal import Decimal

from core.utils import redondear

from .models import Aforo, TarifaAseo

CERO = Decimal("0")


class SinTarifaAseo(Exception):
    pass


def liquidar(suscriptor, fecha):
    """Conceptos de aseo del suscriptor (lista de dicts como tarifas.calculo.liquidar)."""
    t = TarifaAseo.para(suscriptor.uso, suscriptor.estrato, fecha)
    if not t:
        raise SinTarifaAseo(f"No hay tarifa de aseo vigente para {suscriptor.clase_uso} ({suscriptor.codigo}).")
    aforo = Aforo.objects.filter(suscriptor=suscriptor, vigente=True).first()
    unidades = aforo.unidades if aforo and aforo.tipo == "MULTIUSUARIO" else 1
    if aforo and aforo.tipo == "AFORO":
        tna, ta = aforo.toneladas_mes, aforo.toneladas_aprovechables
    elif aforo and aforo.tipo == "MULTIUSUARIO" and aforo.toneladas_mes:
        tna, ta = aforo.toneladas_mes / unidades, aforo.toneladas_aprovechables / unidades
    else:
        tna, ta = t.trna, t.ta
    desocupado = aforo and aforo.tipo == "DESOCUPADO"
    if desocupado:  # predio desocupado: solo componentes fijos de limpieza y comercialización
        tna = ta = CERO
    toneladas = (t.trbl + t.trlu + tna + (CERO if desocupado else t.trra))
    cf = t.cft * unidades
    variable = t.cvna * toneladas * unidades
    aprov = t.vba * ta * unidades
    tipo_cf, tipo_var, tipo_apr = ("CF_ASE", "VAR_ASE", "APR_ASE") if t.prestador.propio else ("ASEO_TERCERO",) * 3
    etiqueta = "" if t.prestador.propio else f" ({t.prestador.nombre})"
    lineas = [
        {"tipo": tipo_cf, "concepto": f"Aseo cargo fijo{etiqueta}", "cantidad": Decimal(unidades),
         "valor_unitario": t.cft, "valor": redondear(cf)},
        {"tipo": tipo_var, "concepto": f"Aseo recolección, transporte y disposición ({toneladas:.4f} t){etiqueta}",
         "cantidad": (toneladas * unidades).quantize(Decimal("0.0001")), "valor_unitario": t.cvna,
         "valor": redondear(variable)},
    ]
    if aprov:
        lineas.append({"tipo": tipo_apr, "concepto": f"Aseo aprovechamiento ({ta:.4f} t){etiqueta}",
                       "cantidad": (ta * unidades).quantize(Decimal("0.0001")), "valor_unitario": t.vba,
                       "valor": redondear(aprov)})
    base = cf + variable + aprov
    pct = t.porcentaje
    if pct:
        tipo = ("SUBSIDIO" if pct < 0 else "CONTRIBUCION") if t.prestador.propio else "ASEO_TERCERO"
        nombre = "Subsidio" if pct < 0 else "Contribución solidaridad"
        lineas.append({"tipo": tipo, "concepto": f"{nombre} aseo ({abs(pct)}%){etiqueta}", "cantidad": Decimal(1),
                       "valor_unitario": CERO, "valor": redondear(base * pct / 100)})
    return [l for l in lineas if l["valor"]]
