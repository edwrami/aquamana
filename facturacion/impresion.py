"""PDF de facturas para papel preimpreso: cada dato se ubica en coordenadas exactas (mm) del formato."""
import io
from decimal import Decimal

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import code128, qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from core.models import Empresa
from core.utils import moneda

ETIQUETAS = {"numero": "Factura No.", "fecha_emision": "Fecha de expedición", "periodo": "Periodo facturado",
             "codigo": "Código / NIU", "nombre": "Suscriptor", "direccion": "Dirección", "barrio": "Barrio",
             "uso_estrato": "Uso / estrato", "ruta": "Ruta", "medidor": "Medidor", "lectura_anterior": "Lectura anterior",
             "lectura_actual": "Lectura actual", "consumo": "Consumo m³", "promedio": "Promedio m³",
             "total_mes": "Valor del mes", "deuda_anterior": "Deuda anterior", "total_pagar": "TOTAL A PAGAR",
             "fecha_vencimiento": "Pague hasta", "fecha_suspension": "Fecha de suspensión", "mensaje": "",
             "cufe": "CUDE", "codigo_barras": "", "qr": ""}


def _valores(f, empresa):
    s, lec = f.suscriptor, f.lectura
    doc = f.documentos_dian.filter(tipo__in=["DE_SPD", "FACTURA"]).first() if hasattr(f, "documentos_dian") else None
    med = s.medidor_activo
    return {
        "numero": doc.numero if doc and doc.numero else f.numero, "fecha_emision": f.fecha_emision.strftime("%d/%m/%Y"),
        "periodo": str(f.periodo), "codigo": s.codigo, "nombre": s.nombre, "direccion": s.direccion,
        "barrio": s.barrio.nombre if s.barrio_id else "",
        "uso_estrato": f"{s.get_uso_display()} {'E' + str(s.estrato) if s.estrato else ''}".strip(),
        "ruta": f"{s.ruta.codigo if s.ruta_id else ''} - {s.orden_ruta or ''}", "medidor": med.serial if med else "",
        "lectura_anterior": str(lec.lectura_anterior if lec and lec.lectura_anterior is not None else ""),
        "lectura_actual": str(lec.lectura_actual if lec and lec.lectura_actual is not None else ""),
        "consumo": f"{f.consumo_m3}{' (' + f.tipo_consumo.lower() + ')' if f.tipo_consumo != 'LEIDO' else ''}",
        "promedio": str(lec.promedio if lec else ""), "total_mes": moneda(f.total_mes),
        "deuda_anterior": moneda(f.deuda_anterior), "total_pagar": moneda(f.total_pagar),
        "fecha_vencimiento": f.fecha_vencimiento.strftime("%d/%m/%Y"),
        "fecha_suspension": f.periodo.fecha_suspension.strftime("%d/%m/%Y") if f.periodo.fecha_suspension else "",
        "mensaje": empresa.mensaje_factura, "cufe": doc.cufe if doc else "", "qr": (doc.qr or doc.cufe) if doc else "",
        # Código de barras para recaudo: código del suscriptor + número de factura + valor (ajustar al banco)
        "codigo_barras": f"{s.codigo}{f.numero.replace('-', '')}{int(f.total_pagar):010d}",
    }


def _texto(c, x, y, txt, tam=9, negrilla=False, alinear="izquierda", ancho=None):
    c.setFont("Helvetica-Bold" if negrilla else "Helvetica", tam)
    if ancho:  # texto largo en varias líneas
        palabras, linea, yy = str(txt).split(), "", y
        for p in palabras:
            prueba = (linea + " " + p).strip()
            if c.stringWidth(prueba, c._fontname, tam) > ancho * mm and linea:
                c.drawString(x * mm, yy, linea)
                yy -= tam * 1.2
                linea = p
            else:
                linea = prueba
        if linea:
            c.drawString(x * mm, yy, linea)
        return
    (c.drawRightString if alinear == "derecha" else c.drawCentredString if alinear == "centro" else c.drawString)(
        x * mm, y, str(txt))


def pagina(c, f, formato, empresa):
    alto = float(formato.alto_mm)
    dx, dy = float(formato.desplazar_x), float(formato.desplazar_y)
    v = _valores(f, empresa)
    Y = lambda y_mm: (alto - float(y_mm) - dy) * mm  # noqa: E731  (origen arriba-izquierda)
    if not formato.solo_datos:
        c.setFont("Helvetica-Bold", 12)
        c.drawString((15 + dx) * mm, Y(15), empresa.nombre[:80])
        c.setFont("Helvetica", 8)
        c.drawString((15 + dx) * mm, Y(20), f"NIT {empresa.nit} · {empresa.direccion} · {empresa.telefono}")
    for campo in formato.disenio.get("campos", []):
        nombre, x = campo.get("campo"), float(campo.get("x", 0)) + dx
        y = Y(campo.get("y", 0))
        valor = v.get(nombre, "")
        if nombre == "codigo_barras":
            if valor:
                b = code128.Code128(valor, barHeight=float(campo.get("alto", 12)) * mm, barWidth=0.33 * mm)
                b.drawOn(c, x * mm, y - float(campo.get("alto", 12)) * mm)
                c.setFont("Helvetica", 7)
                c.drawString(x * mm, y - float(campo.get("alto", 12)) * mm - 8, valor)
            continue
        if nombre == "qr":
            if valor:
                lado = float(campo.get("tam_mm", 25)) * mm
                w = qr.QrCodeWidget(valor)
                b = w.getBounds()
                d = Drawing(lado, lado, transform=[lado / (b[2] - b[0]), 0, 0, lado / (b[3] - b[1]), 0, 0])
                d.add(w)
                renderPDF.draw(d, c, x * mm, y - lado)
            continue
        if not formato.solo_datos and ETIQUETAS.get(nombre):
            c.setFont("Helvetica", 6)
            c.drawString(x * mm, y + 9, ETIQUETAS[nombre])
        _texto(c, x, y, valor, float(campo.get("tam", 9)), campo.get("negrilla", False),
               campo.get("alinear", "izquierda"), campo.get("ancho"))
    t = formato.disenio.get("conceptos", {})
    if t:
        y = float(t.get("y", 100))
        for d in list(f.detalles.all())[: int(t.get("max_filas", 20))]:
            _texto(c, float(t.get("x", 20)) + dx, Y(y), d.concepto[:70], float(t.get("tam", 9)))
            _texto(c, float(t.get("x_valor", 190)) + dx, Y(y), moneda(d.valor), float(t.get("tam", 9)),
                   alinear="derecha")
            y += float(t.get("alto_fila", 5))


def pdf(facturas, formato):
    empresa = Empresa.get()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(float(formato.ancho_mm) * mm, float(formato.alto_mm) * mm))
    c.setTitle("Facturas SIAA")
    for f in facturas:
        pagina(c, f, formato, empresa)
        c.showPage()
    c.save()
    return buf.getvalue()


def calibracion(formato):
    """Hoja con cuadrícula cada 10 mm y la ubicación de cada campo, para superponer sobre el preimpreso."""
    buf = io.BytesIO()
    ancho, alto = float(formato.ancho_mm), float(formato.alto_mm)
    c = canvas.Canvas(buf, pagesize=(ancho * mm, alto * mm))
    c.setStrokeColorRGB(0.75, 0.75, 0.75)
    c.setFont("Helvetica", 5)
    for x in range(0, int(ancho) + 1, 10):
        c.line(x * mm, 0, x * mm, alto * mm)
        c.drawString(x * mm + 1, alto * mm - 6, str(x))
    for y in range(0, int(alto) + 1, 10):
        c.line(0, (alto - y) * mm, ancho * mm, (alto - y) * mm)
        c.drawString(1, (alto - y) * mm + 1, str(y))
    c.setFillColorRGB(0.8, 0, 0)
    dx, dy = float(formato.desplazar_x), float(formato.desplazar_y)
    for campo in formato.disenio.get("campos", []):
        x, y = float(campo["x"]) + dx, float(campo["y"]) + dy
        c.circle(x * mm, (alto - y) * mm, 0.8 * mm, fill=1)
        c.setFont("Helvetica", 7)
        c.drawString(x * mm + 2, (alto - y) * mm + 2, campo["campo"])
    c.showPage()
    c.save()
    return buf.getvalue()
