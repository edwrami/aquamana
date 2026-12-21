"""Valores iniciales de retención en la fuente 2026. VERIFIQUE CON SU CONTADOR: la DIAN y el Gobierno
cambian bases y tarifas; el administrador los edita en Tesorería → Conceptos de retención."""
from decimal import Decimal as D

NORMA = "Art. 392 y ss. E.T.; Decreto 572 de 2025 (verificar vigencia y fechas de aplicación)"

CONCEPTOS = [
    # codigo, nombre, impuesto, base_sobre, base_uvt, declarante, no_declarante, juridica, activo
    ("RF-COMPRAS", "Compras generales", "RENTA", "SUBTOTAL", D("10"), D("2.5"), D("3.5"), None, True),
    ("RF-SERVICIOS", "Servicios generales", "RENTA", "SUBTOTAL", D("2"), D("4"), D("6"), None, True),
    ("RF-HONORARIOS", "Honorarios y comisiones", "RENTA", "SUBTOTAL", D("0"), D("10"), D("10"), D("11"), True),
    ("RF-ARR-INMUEBLES", "Arrendamiento de bienes inmuebles", "RENTA", "SUBTOTAL", D("10"), D("3.5"), D("3.5"), None, True),
    ("RF-ARR-MUEBLES", "Arrendamiento de bienes muebles", "RENTA", "SUBTOTAL", D("0"), D("4"), D("4"), None, True),
    ("RF-TRANSPORTE", "Servicio de transporte de carga", "RENTA", "SUBTOTAL", D("2"), D("1"), D("1"), None, True),
    ("RF-OBRA", "Contratos de construcción y urbanización", "RENTA", "SUBTOTAL", D("10"), D("2"), D("2"), None, True),
    ("RF-ASEO-VIGILANCIA", "Servicios de aseo y vigilancia (sobre AIU)", "RENTA", "SUBTOTAL", D("2"), D("2"), D("2"), None, True),
    ("RIVA-15", "Retención de IVA (15% del IVA)", "IVA", "IVA", D("0"), D("15"), D("15"), None, True),
    ("RICA", "Retención de ICA (tarifa del acuerdo municipal)", "ICA", "SUBTOTAL", D("0"), D("0"), None, None, False),
]


def cargar_conceptos():
    from .models import ConceptoRetencion

    for cod, nombre, imp, base_sobre, base, dec, nodec, jur, activo in CONCEPTOS:
        ConceptoRetencion.objects.get_or_create(codigo=cod, defaults=dict(
            nombre=nombre, impuesto=imp, base_sobre=base_sobre, base_minima_uvt=base, tarifa_declarante=dec,
            tarifa_no_declarante=nodec, tarifa_juridica=jur, activo=activo, norma=NORMA))
