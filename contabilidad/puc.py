"""Plan de cuentas básico (simplificado, inspirado en el catálogo CGN para empresas de servicios públicos)."""

PUC_BASICO = [
    ("1105", "Caja", "D"),
    ("1110", "Depósitos en instituciones financieras (Bancos)", "D"),
    ("1318", "Cuentas por cobrar - Prestación de servicios públicos", "D"),
    ("1337", "Subsidios por cobrar - Fondo de Solidaridad (FSRI)", "D"),
    ("1384", "Otras cuentas por cobrar - Acuerdos de pago", "D"),
    ("1386", "Deterioro de cuentas por cobrar", "C"),
    ("1515", "Inventario de materiales para la prestación de servicios", "D"),
    ("1635", "Propiedad, planta y equipo - Redes de acueducto y alcantarillado", "D"),
    ("2401", "Cuentas por pagar - Proveedores", "C"),
    ("2450", "Avances y anticipos recibidos (saldos a favor)", "C"),
    ("2490", "Contribuciones de solidaridad por transferir (FSRI)", "C"),
    ("2505", "Salarios y prestaciones por pagar", "C"),
    ("3105", "Capital fiscal / social", "C"),
    ("3230", "Resultado del ejercicio", "C"),
    ("4321", "Ingresos - Servicio de acueducto", "C"),
    ("4322", "Ingresos - Servicio de alcantarillado", "C"),
    ("4390", "Ingresos - Otros servicios (reconexiones, conexiones, cargos)", "C"),
    ("4802", "Ingresos financieros - Intereses de mora y financiación", "C"),
    ("5101", "Gastos de personal", "D"),
    ("5111", "Gastos generales", "D"),
    ("6305", "Costo de ventas - Servicio de acueducto", "D"),
    ("6310", "Costo de ventas - Servicio de alcantarillado", "D"),
]

CUENTAS = {
    "CAJA": "1105",
    "BANCOS": "1110",
    "CXC": "1318",
    "SUBSIDIOS": "1337",
    "FINANCIACIONES": "1384",
    "ANTICIPOS": "2450",
    "CONTRIBUCIONES": "2490",
    "INGRESO_ACUEDUCTO": "4321",
    "INGRESO_ALCANTARILLADO": "4322",
    "OTROS_INGRESOS": "4390",
    "INTERESES": "4802",
}

# Concepto de factura -> cuenta contable
CUENTA_POR_CONCEPTO = {
    "CF_ACU": "INGRESO_ACUEDUCTO", "BAS_ACU": "INGRESO_ACUEDUCTO", "COM_ACU": "INGRESO_ACUEDUCTO",
    "SUN_ACU": "INGRESO_ACUEDUCTO",
    "CF_ALC": "INGRESO_ALCANTARILLADO", "BAS_ALC": "INGRESO_ALCANTARILLADO", "COM_ALC": "INGRESO_ALCANTARILLADO",
    "SUN_ALC": "INGRESO_ALCANTARILLADO",
    "SUBSIDIO": "SUBSIDIOS", "CONTRIBUCION": "CONTRIBUCIONES",
    "INTERES_MORA": "INTERESES", "CUOTA_CAPITAL": "FINANCIACIONES", "CUOTA_INTERES": "INTERESES",
    "CARGO_ADICIONAL": "OTROS_INGRESOS", "SALDO_FAVOR": "ANTICIPOS",
    "CF_ASE": "INGRESO_ASEO", "VAR_ASE": "INGRESO_ASEO", "APR_ASE": "INGRESO_ASEO",
    "ASEO_TERCERO": "RECURSOS_TERCEROS",
}
