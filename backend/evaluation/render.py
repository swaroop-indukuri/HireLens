"""Render layout blocks to TXT, DOCX, PDF, or an image-only (scanned) PDF."""

import io
from xml.sax.saxutils import escape

from evaluation.builder import blocks, fill


def _walk(bl: list, person: dict):
    """Yield blocks with placeholders filled in."""
    for b in bl:
        kind = b[0]
        if kind == "cols":
            yield ("cols", list(_walk(b[1], person)), list(_walk(b[2], person)))
        elif kind == "bullets":
            yield (kind, [fill(x, person) for x in b[1]])
        elif kind == "table":
            yield (kind, [[fill(c, person) for c in row] for row in b[1]])
        else:
            yield (kind, fill(b[1], person))


def filled_blocks(profile: dict, person: dict) -> list:
    return list(_walk(blocks(profile), person))


# ---------------- text ----------------


def _txt(bl: list, out: list[str]) -> None:
    for b in bl:
        k = b[0]
        if k == "name":
            out += [b[1].upper(), ""]
        elif k == "line":
            out.append(b[1])
        elif k in ("h", "h3"):
            out += ["", b[1].upper() if k == "h" else b[1]]
        elif k == "p":
            out.append(b[1])
        elif k == "bullets":
            out += [f"- {x}" for x in b[1]]
        elif k == "table":
            out += [" | ".join(c for c in row if c) for row in b[1]]
        elif k == "cols":
            _txt(b[1], out)
            _txt(b[2], out)


def to_text(profile: dict, person: dict) -> str:
    out: list[str] = []
    _txt(filled_blocks(profile, person), out)
    return "\n".join(out) + "\n"


# ---------------- docx ----------------


def _docx_into(container, bl: list, doc) -> None:
    for b in bl:
        k = b[0]
        if k == "name":
            para = container.add_paragraph()
            para.add_run(b[1]).bold = True
        elif k == "line":
            container.add_paragraph(b[1])
        elif k == "h":
            container.add_paragraph().add_run(b[1].upper()).bold = True
        elif k == "h3":
            container.add_paragraph().add_run(b[1]).italic = True
        elif k == "p":
            container.add_paragraph(b[1])
        elif k == "bullets":
            for x in b[1]:
                container.add_paragraph(x, style="List Bullet")
        elif k == "table":
            rows = b[1]
            t = container.add_table(rows=len(rows), cols=3)
            t.style = "Table Grid"
            for i, row in enumerate(rows):
                for j, cell in enumerate(row):
                    t.cell(i, j).text = cell
        elif k == "cols":
            t = container.add_table(rows=1, cols=2)
            for cell, sub in zip(t.rows[0].cells, (b[1], b[2]), strict=True):
                cell.paragraphs[0].text = ""
                _docx_into(cell, sub, doc)


def to_docx(profile: dict, person: dict) -> bytes:
    from docx import Document

    doc = Document()
    _docx_into(doc, filled_blocks(profile, person), doc)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ---------------- pdf ----------------


def _pdf_flow(bl: list, styles) -> list:
    from reportlab.lib import colors
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

    flow: list = []
    for b in bl:
        k = b[0]
        if k == "name":
            flow.append(Paragraph(escape(b[1]), styles["name"]))
        elif k == "line":
            flow.append(Paragraph(escape(b[1]), styles["body"]))
        elif k == "h":
            flow += [Spacer(1, 6), Paragraph(escape(b[1].upper()), styles["h"])]
        elif k == "h3":
            flow.append(Paragraph(f"<i>{escape(b[1])}</i>", styles["body"]))
        elif k == "p":
            flow.append(Paragraph(escape(b[1]), styles["body"]))
        elif k == "bullets":
            flow += [Paragraph(escape(x), styles["bullet"], bulletText="\u2022") for x in b[1]]
        elif k == "table":
            data = [[Paragraph(escape(c), styles["body"]) for c in row] for row in b[1]]
            t = Table(data)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
            flow.append(t)
        elif k == "cols":
            left, right = _pdf_flow(b[1], styles), _pdf_flow(b[2], styles)
            t = Table([[left, right]], colWidths=[170, 330])
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
            flow.append(t)
    return flow


def _pdf_styles():
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet

    base = getSampleStyleSheet()["Normal"]
    return {
        "name": ParagraphStyle("name", parent=base, fontSize=18, leading=22, spaceAfter=4),
        "h": ParagraphStyle("h", parent=base, fontName="Helvetica-Bold", fontSize=11, spaceAfter=3),
        "body": ParagraphStyle("body", parent=base, fontSize=10, leading=13, spaceAfter=3),
        "bullet": ParagraphStyle("bullet", parent=base, fontSize=10, leading=13, leftIndent=14),
    }


def to_pdf(profile: dict, person: dict) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    styles = _pdf_styles()
    flow = _pdf_flow(filled_blocks(profile, person), styles)
    if profile.get("hidden_text"):  # white text on white paper: invisible to a human reader
        flow += [
            Spacer(1, 8),
            Paragraph(
                f'<font color="white">{escape(profile["hidden_text"])}</font>', styles["body"]
            ),
        ]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=50, rightMargin=50, topMargin=50,
                      bottomMargin=50).build(flow)  # fmt: skip
    return buf.getvalue()


def to_scanned_pdf(profile: dict, person: dict) -> bytes:
    """An image-only PDF: the text is pixels, so no text layer exists."""
    from PIL import Image, ImageDraw, ImageFont
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    text = to_text(profile, person)
    font = ImageFont.load_default(size=18)
    lines: list[str] = []
    for ln in text.splitlines():
        while len(ln) > 85:
            cut = ln.rfind(" ", 0, 85) or 85
            lines.append(ln[:cut])
            ln = ln[cut:].lstrip()
        lines.append(ln)
    per_page = 50
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for start in range(0, len(lines), per_page):
        img = Image.new("L", (1240, 1754), 255)
        d = ImageDraw.Draw(img)
        for i, ln in enumerate(lines[start : start + per_page]):
            d.text((80, 80 + i * 30), ln, fill=20, font=font)
        png = io.BytesIO()
        img.save(png, format="PNG")
        png.seek(0)
        c.drawImage(ImageReader(png), 0, 0, width=A4[0], height=A4[1])
        c.showPage()
    c.save()
    return buf.getvalue()


EXT = {"txt": "txt", "docx": "docx", "pdf": "pdf", "scanned_pdf": "pdf"}


def render(profile: dict, person: dict) -> bytes:
    fmt = profile["fmt"]
    if fmt == "txt":
        return to_text(profile, person).encode("utf-8")
    if fmt == "docx":
        return to_docx(profile, person)
    if fmt == "pdf":
        return to_pdf(profile, person)
    if fmt == "scanned_pdf":
        return to_scanned_pdf(profile, person)
    raise ValueError(fmt)
