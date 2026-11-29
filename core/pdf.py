"""Susun laporan A4 dari ringkasan, grafik vektor, dan tabel detail."""
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import CondPageBreak, LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .reports import COLUMNS, INTERVALS, KINDS, cell, duration

INK = colors.HexColor("#152725")
MUTED = colors.HexColor("#415653")
FOREST = colors.HexColor("#203d34")
GREEN = colors.HexColor("#729b38")
LIME = colors.HexColor("#d7eea4")
LINE = colors.HexColor("#d3dfd7")
LIGHT = colors.HexColor("#eef5ee")
PALE = colors.HexColor("#f7faf7")
MARGIN = 18 * mm

BODY = ParagraphStyle("Body", fontName="Helvetica", fontSize=10, leading=15, textColor=INK)
SMALL = ParagraphStyle("Small", parent=BODY, fontSize=9, leading=13, textColor=MUTED)
HEADING = ParagraphStyle("Section", parent=BODY, fontName="Helvetica-Bold", fontSize=13,
                         leading=18, spaceBefore=15, spaceAfter=5, keepWithNext=True)
TABLE_HEADING = ParagraphStyle("TableSection", parent=HEADING, keepWithNext=False)
HERO = ParagraphStyle("Title", parent=BODY, fontName="Helvetica-Bold", fontSize=23, leading=28,
                      textColor=colors.white)
BRAND = ParagraphStyle("Brand", parent=SMALL, fontName="Helvetica-Bold", textColor=LIME)
HERO_META = ParagraphStyle("ReportMeta", parent=SMALL, textColor=colors.HexColor("#e5efe6"))
METRIC = ParagraphStyle("Metric", parent=BODY, fontName="Helvetica-Bold", fontSize=15, leading=19)
CELL = ParagraphStyle("Cell", parent=SMALL, textColor=INK)
COLUMN = ParagraphStyle("Column", parent=CELL, fontName="Helvetica-Bold")


def paragraph(text, style=BODY):
    return Paragraph(escape(str(text)), style)


def report_header(report, width):
    kind = KINDS.get(report["tipe"], "Semua jenis kejadian")
    content = [
        paragraph("Melek id", BRAND),
        Spacer(1, 3),
        paragraph("Laporan pemantauan", HERO),
        Spacer(1, 7),
        paragraph(report["label"], HERO_META),
        paragraph(f"{kind}   ·   {report['total']} kejadian sesuai filter", HERO_META),
    ]
    return Table([[content]], colWidths=[width], style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), FOREST),
        ("LEFTPADDING", (0, 0), (-1, -1), 18),
        ("RIGHTPADDING", (0, 0), (-1, -1), 18),
        ("TOPPADDING", (0, 0), (-1, -1), 16),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 16),
    ]))


def summary(report, width):
    metrics = [(KINDS[kind], count) for kind, count in report["totals"].items()
               if not report["tipe"] or report["tipe"] == kind]
    metrics.append(("Durasi kamera tercatat", duration(report["seconds"]) if report["monitored"] else "—"))
    entries = [[paragraph(value, METRIC), paragraph(label, SMALL)] for label, value in metrics]
    return Table([entries], colWidths=[width / len(entries)] * len(entries), style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("INNERGRID", (0, 0), (-1, -1), 1, colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 11),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))


def chart(bins, ticks, width):
    height, left, right, bottom, top = 135, 32, width - 12, 35, 120
    drawing = Drawing(width, height)
    drawing.add(Rect(0, 0, width, height, rx=6, ry=6, fillColor=PALE, strokeColor=LINE, strokeWidth=.5))
    dx = (right - left) / len(bins)
    maximum = ticks[-1]
    for count in ticks:
        y = bottom + (top - bottom) * count / maximum
        drawing.add(Line(left, y, right, y, strokeColor=LINE, strokeWidth=.6))
        drawing.add(String(left - 6, y - 3, str(count), textAnchor="end",
                           fontName="Helvetica", fontSize=8, fillColor=MUTED))

    for i, item in enumerate(bins):
        x = left + i * dx
        center = x + dx / 2
        bar_width = min(dx * .66, 28)
        y = bottom
        for kind, color in (("NGANTUK", FOREST), ("MENGUAP", GREEN)):
            height = (top - bottom) * item[kind] / maximum
            if height:
                drawing.add(Rect(center - bar_width / 2, y, bar_width, height, fillColor=color, strokeColor=None))
            y += height
        drawing.add(Rect(x + 1, bottom - 8, dx - 2, 3, strokeColor=None,
                         fillColor=GREEN if item["monitored"] else LINE))
        if i in {0, len(bins) // 2, len(bins) - 1}:
            if len(bins) == 1:
                anchor, position = "middle", center
            elif i == 0:
                anchor, position = "start", x
            elif i == len(bins) - 1:
                anchor, position = "end", x + dx
            else:
                anchor, position = "middle", center
            drawing.add(String(position, 12, item["label"], textAnchor=anchor,
                               fontName="Helvetica", fontSize=8, fillColor=MUTED))
    return drawing


def event_table(rows, columns, width):
    weights = {"ts": 1.4, "session_id": .6, "tipe": 1.2, "duration": .85, "value": .95, "detail": 1.15}
    total_weight = sum(weights[key] for key in columns)
    widths = [width * weights[key] / total_weight for key in columns]
    header = [paragraph(COLUMNS[key], COLUMN) for key in columns]

    def display(row, key):
        if key == "ts" and row[key]:
            try:
                return datetime.fromisoformat(row[key]).strftime("%d/%m/%Y %H:%M:%S")
            except ValueError:
                pass
        return cell(row, key)

    entries = [[paragraph(display(row, key), CELL) for key in columns] for row in rows]
    return LongTable([header, *entries], colWidths=widths, repeatRows=1, splitInRow=1, style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
        ("LINEBELOW", (0, 0), (-1, 0), .8, LINE),
        ("LINEBELOW", (0, 1), (-1, -1), .35, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))


def build(report, sections, columns):
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                            topMargin=17 * mm, bottomMargin=18 * mm, title="Laporan pemantauan Melek id",
                            author="Melek id")
    width = doc.width - 12
    story = [report_header(report, width)]
    if not report["total"] and "insight" not in sections:
        story += [Spacer(1, 8), paragraph(report["insight"], SMALL)]
    if report["legacy"]:
        story += [Spacer(1, 8), paragraph(f"{report['legacy']} kejadian lama tidak memiliki catatan durasi kamera.", SMALL)]
    if "summary" in sections:
        story += [paragraph("Ringkasan statistik", HEADING), summary(report, width)]
    if "insight" in sections:
        story += [paragraph("Catatan periode", HEADING), paragraph(report["insight"])]
    if "chart" in sections:
        story.append(paragraph("Grafik tren", HEADING))
        if report["bins"] and (report["monitored"] or report["total"]):
            story.append(paragraph("Jumlah kejadian per " + INTERVALS[report["interval"]].lower() + " · WIB", SMALL))
            story.append(Paragraph(
                '<font color="#203d34">■</font> Indikasi kantuk &nbsp;&nbsp; '
                '<font color="#729b38">■</font> Menguap &nbsp;&nbsp; '
                'Garis bawah hijau menunjukkan kamera aktif.', SMALL,
            ))
            maximum = max(1, max(item["total"] for item in report["bins"]))
            step = (maximum + 3) // 4
            ticks = range(0, maximum + step, step)
            for start in range(0, len(report["bins"]), 36):
                story += [Spacer(1, 6), chart(report["bins"][start:start + 36], ticks, width)]
        else:
            story.append(paragraph("Belum ada data pemantauan pada rentang ini.", SMALL))
    if "table" in sections:
        story += [CondPageBreak(84), paragraph("Tabel detail kejadian", TABLE_HEADING)]
        if report["rows"]:
            story.append(event_table(report["rows"], columns, width))
        else:
            story.append(paragraph("Tidak ada kejadian yang sesuai dengan filter.", SMALL))

    def footer(canvas, document):
        left = MARGIN + 6
        right = A4[0] - left
        canvas.setStrokeColor(LINE)
        canvas.line(left, 13 * mm, right, 13 * mm)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(left, 9 * mm, "Melek id  /  WIB (UTC+7)")
        canvas.drawRightString(right, 9 * mm, f"Halaman {document.page}")
        if document.page > 1:
            canvas.drawString(left, A4[1] - 12 * mm, "Melek id  /  Laporan pemantauan")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    output.seek(0)
    return output
