"""Laporan A4 dengan grafik vektor dan tabel yang dapat melanjutkan ke halaman berikutnya."""
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from .reports import COLUMNS, INTERVALS, KINDS, cell, duration

INK = colors.HexColor("#152436")
GREEN = colors.HexColor("#799A00")
LIGHT = colors.HexColor("#EDF2E3")


def chart(bins, maximum, width):
    height, left, bottom, top = 132, 30, 32, 115
    drawing = Drawing(width, height)
    dx = (width-left-4)/len(bins)
    for count in sorted({0, maximum//2, maximum}):
        y = bottom+(top-bottom)*count/maximum
        drawing.add(Line(left, y, width-2, y, strokeColor=colors.lightgrey, strokeWidth=.5))
        drawing.add(String(left-5, y-2, str(count), textAnchor="end", fontSize=8))
    for i, b in enumerate(bins):
        x = left+i*dx
        y = bottom
        for kind, color in [("NGANTUK", INK), ("MENGUAP", GREEN)]:
            h = (top-bottom)*b[kind]/maximum
            drawing.add(Rect(x+dx*.15, y, dx*.7, h, fillColor=color, strokeColor=None))
            y += h
        drawing.add(Rect(x+.5, bottom-7, dx-1, 4, strokeColor=None,
                         fillColor=GREEN if b["monitored"] else colors.lightgrey))
        if i in {0, len(bins)//2, len(bins)-1}:
            anchor = "start" if i == 0 else "end" if i == len(bins)-1 else "middle"
            pos = x if i == 0 else x+dx if i == len(bins)-1 else x+dx/2
            drawing.add(String(pos, 9, b["label"], textAnchor=anchor, fontSize=8))
    return drawing


def build(r, sections, columns):
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, leftMargin=17*mm, rightMargin=17*mm,
                            topMargin=18*mm, bottomMargin=18*mm, title="Laporan Melek id")
    styles = getSampleStyleSheet()
    small = ParagraphStyle("Cell", fontName="Helvetica", fontSize=8, leading=11,
                           textColor=INK, splitLongWords=True)
    width = doc.width-12
    story = [Paragraph("Melek id", styles["Title"]), Paragraph("Laporan pemantauan", styles["Heading2"])]

    def line(text, style="BodyText"):
        story.append(Paragraph(escape(str(text)), styles[style]))

    line(r["label"])
    line("Jenis kejadian · " + KINDS.get(r["tipe"], "Semua"))
    line(f"{r['total']} kejadian sesuai filter")
    if not r["total"]:
        line(r["insight"])
    if r["legacy"]:
        line(f"{r['legacy']} kejadian lama memiliki cakupan kamera yang tidak diketahui.")
    if "summary" in sections:
        line("Ringkasan statistik", "Heading2")
        for kind, count in r["totals"].items():
            if not r["tipe"] or r["tipe"] == kind:
                line(f"{KINDS[kind]} · {count} kejadian")
        line("Durasi kamera tercatat · " + (duration(r["seconds"]) if r["monitored"] else "—"))
    if "insight" in sections:
        line("Insight", "Heading2")
        if r["total"]:
            line(r["insight"])
        else:
            line(r["state"])
    if "chart" in sections:
        line("Grafik tren", "Heading2")
        line("Jumlah kejadian per " + INTERVALS[r["interval"]].lower() + " · WIB")
        line("Batang gelap = indikasi kantuk, hijau = menguap. Garis bawah hijau menandai kamera aktif, abu-abu tanpa rekaman sesi.")
        maximum = max([1, *(b["total"] for b in r["bins"])])
        for i in range(0, len(r["bins"]), 36):
            story.append(chart(r["bins"][i:i+36], maximum, width))
    if "table" in sections:
        line("Tabel detail kejadian", "Heading2")
        weights = {"ts": 1.35, "session_id": .55, "tipe": 1.1, "duration": .85, "value": .9, "detail": 1.35}
        total_weight = sum(weights[c] for c in columns)
        widths = [width*weights[c]/total_weight for c in columns]
        header = [Paragraph(f"<b>{escape(COLUMNS[c])}</b>", small) for c in columns]
        rows = [[Paragraph(escape(cell(row, c)), small) for c in columns] for row in r["rows"]]
        story.append(Spacer(1, 4))
        table = LongTable([header, *rows], colWidths=widths, repeatRows=1, splitInRow=1)
        table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),LIGHT),
                                   ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white, colors.HexColor("#F6F7F9")]),
                                   ("VALIGN",(0,0),(-1,-1),"TOP"),
                                   ("TOPPADDING",(0,0),(-1,-1),5), ("BOTTOMPADDING",(0,0),(-1,-1),5)]))
        story.append(table)

    def footer(canvas, document):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(INK)
        canvas.drawString(17*mm, 10*mm, "Melek id  /  WIB (UTC+7)")
        canvas.drawRightString(A4[0]-17*mm, 10*mm, f"Halaman {document.page}")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    output.seek(0)
    return output
