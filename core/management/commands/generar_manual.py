"""Genera el manual de usuario completo en PDF (docs/manual/*.md) y lo deja en el Escritorio.

    python manage.py generar_manual
"""
import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import ListFlowable, ListItem, PageBreak, Paragraph, SimpleDocTemplate, Spacer
from reportlab.platypus.tableofcontents import TableOfContents

AZUL = colors.HexColor("#0D6EFD")


class Manual(SimpleDocTemplate):
    def afterFlowable(self, f):
        if isinstance(f, Paragraph) and f.style.name in ("Cap", "Sec"):
            nivel = 0 if f.style.name == "Cap" else 1
            self.notify("TOCEntry", (nivel, f.getPlainText(), self.page))


def _inline(t):
    t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"`(.+?)`", r"<font face='Courier'>\1</font>", t)
    return t


class Command(BaseCommand):
    help = "Genera el manual de usuario en PDF en el Escritorio."

    def add_arguments(self, parser):
        parser.add_argument("--salida")

    def handle(self, *args, **o):
        from core.models import Empresa
        try:
            empresa = Empresa.get().nombre
        except Exception:
            empresa = ""
        salida = Path(o["salida"]) if o["salida"] else settings.CARPETA_LOCAL.parent / "Manual de usuario SIAA.pdf"
        st = getSampleStyleSheet()
        cap = ParagraphStyle("Cap", parent=st["Heading1"], textColor=AZUL, fontSize=18, spaceAfter=10)
        sec = ParagraphStyle("Sec", parent=st["Heading2"], fontSize=13, spaceBefore=10, spaceAfter=4)
        txt = ParagraphStyle("Txt", parent=st["BodyText"], fontSize=10.5, leading=14.5)
        tit = ParagraphStyle("Tit", parent=st["Title"], fontSize=28, textColor=AZUL, alignment=TA_CENTER)
        historia = [Spacer(1, 6 * cm), Paragraph("Manual de usuario de SIAA", tit), Spacer(1, 0.6 * cm),
                    Paragraph("Sistema Integral de Acueducto, Alcantarillado y Aseo", ParagraphStyle(
                        "s", parent=txt, alignment=TA_CENTER, fontSize=14)),
                    Spacer(1, 0.4 * cm), Paragraph(_inline(empresa), ParagraphStyle("e", parent=txt, alignment=TA_CENTER)),
                    Spacer(1, 1.2 * cm), Paragraph("Creado por <b>ERAsoft</b> · Edwin Ramírez", ParagraphStyle(
                        "autor", parent=txt, alignment=TA_CENTER, fontSize=12)),
                    Spacer(1, 2 * cm), Paragraph("Este manual explica paso a paso cómo instalar y usar cada módulo, "
                                                 "pensado para personas sin conocimientos de sistemas. También se "
                                                 "puede consultar dentro de SIAA en el menú «Manual de usuario».",
                                                 ParagraphStyle("i", parent=txt, alignment=TA_CENTER)), PageBreak(),
                    Paragraph("Contenido", ParagraphStyle("Indice", parent=cap))]
        toc = TableOfContents()
        toc.levelStyles = [ParagraphStyle("t0", fontSize=11, leftIndent=0, leading=15, fontName="Helvetica-Bold"),
                           ParagraphStyle("t1", fontSize=9.5, leftIndent=18, leading=12)]
        historia += [toc, PageBreak()]
        for archivo in sorted((Path(settings.BASE_DIR) / "docs" / "manual").glob("*.md")):
            lista, ordenada = [], False

            def cerrar():
                nonlocal lista
                if lista:
                    historia.append(ListFlowable([ListItem(Paragraph(_inline(x), txt), leftIndent=12) for x in lista],
                                                 bulletType="1" if ordenada else "bullet", leftIndent=14,
                                                 bulletFontSize=9))
                    lista = []
            for linea in archivo.read_text(encoding="utf-8").splitlines():
                l = linea.rstrip()
                m_item = re.match(r"^\s*(\d+\.|[-*]) (.*)", l)
                if m_item:
                    es_ord = m_item.group(1)[0].isdigit()
                    if lista and es_ord != ordenada:
                        cerrar()
                    ordenada = es_ord
                    lista.append(m_item.group(2))
                    continue
                cerrar()
                if l.startswith("# "):
                    historia.append(Paragraph(_inline(l[2:]), cap))
                elif l.startswith("## "):
                    historia.append(Paragraph(_inline(l[3:]), sec))
                elif l.strip():
                    historia.append(Paragraph(_inline(l), txt))
            cerrar()
            historia.append(PageBreak())

        def pie(c, d):
            c.saveState()
            c.setFont("Helvetica", 8)
            c.setFillColor(colors.grey)
            c.drawString(2 * cm, 1.2 * cm, "Manual de usuario SIAA · ERAsoft · Edwin Ramírez")
            c.drawRightString(letter[0] - 2 * cm, 1.2 * cm, f"Página {d.page}")
            c.restoreState()
        doc = Manual(str(salida), pagesize=letter, leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=2 * cm,
                     bottomMargin=2 * cm, title="Manual de usuario SIAA", author="ERAsoft - Edwin Ramírez")
        doc.multiBuild(historia, onLaterPages=pie)
        self.stdout.write(self.style.SUCCESS(f"Manual generado: {salida}"))
