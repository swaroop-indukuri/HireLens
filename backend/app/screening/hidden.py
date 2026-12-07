"""Text extraction that separates visible text from hidden text.

Hidden = white text (unless drawn over a coloured fill), text smaller than 2 pt, and Word's
"hidden" font attribute. Hidden text is returned separately so it can be flagged and kept
away from the AI. Limits: text hidden by other means (clipped, off-page, covered by images)
is not detected, and white text on a coloured background in DOCX files can be flagged
wrongly. The recruiter always sees the flag.
"""

import io
from collections.abc import Iterator
from dataclasses import dataclass, field

TINY_PT = 2.0


@dataclass
class ExtractedDocument:
    visible_text: str
    hidden_text: str = ""
    hidden_reasons: list[str] = field(default_factory=list)


def _is_white(color) -> bool:
    if color is None:
        return False
    if isinstance(color, (int, float)):
        return color >= 0.95
    try:
        vals = [float(v) for v in color]
    except (TypeError, ValueError):
        return False
    if len(vals) == 1:
        return vals[0] >= 0.95
    if len(vals) == 3:
        return all(v >= 0.95 for v in vals)
    if len(vals) == 4:  # CMYK
        return all(v <= 0.05 for v in vals)
    return False


def _walk(obj) -> Iterator:
    yield obj
    if hasattr(obj, "__iter__") and not isinstance(obj, str):
        try:
            for child in obj:
                yield from _walk(child)
        except TypeError:
            return


def extract_pdf(data: bytes) -> ExtractedDocument:
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LAParams, LTAnno, LTChar, LTRect, LTTextLine

    visible_pages: list[str] = []
    hidden_parts: list[str] = []
    white = tiny = 0

    for page in extract_pages(io.BytesIO(data), laparams=LAParams()):
        fills = [
            o.bbox
            for o in _walk(page)
            if isinstance(o, LTRect) and o.fill and not _is_white(o.non_stroking_color)
        ]
        page_lines: list[str] = []
        for line in (o for o in _walk(page) if isinstance(o, LTTextLine)):
            vis: list[str] = []
            hid: list[str] = []
            for ch in line:
                if isinstance(ch, LTAnno):
                    vis.append(ch.get_text())
                    continue
                if not isinstance(ch, LTChar):
                    continue
                reason = None
                if ch.size < TINY_PT and ch.get_text().strip():
                    reason = "tiny"
                elif _is_white(ch.graphicstate.ncolor):
                    cx, cy = (ch.x0 + ch.x1) / 2, (ch.y0 + ch.y1) / 2
                    on_fill = any(x0 <= cx <= x1 and y0 <= cy <= y1 for x0, y0, x1, y1 in fills)
                    if not on_fill:
                        reason = "white"
                if reason:
                    hid.append(ch.get_text())
                    if ch.get_text().strip():
                        white += reason == "white"
                        tiny += reason == "tiny"
                else:
                    vis.append(ch.get_text())
            text = "".join(vis).strip()
            if text:
                page_lines.append(text)
            if "".join(hid).strip():
                hidden_parts.append("".join(hid).strip())
        visible_pages.append("\n".join(page_lines))

    reasons = []
    if white:
        reasons.append(f"white text, {white} characters")
    if tiny:
        reasons.append(f"text under {TINY_PT:g} pt, {tiny} characters")
    return ExtractedDocument("\n\n".join(visible_pages), "\n".join(hidden_parts), reasons)


def extract_docx(data: bytes) -> ExtractedDocument:
    from docx import Document
    from docx.shared import Pt

    doc = Document(io.BytesIO(data))

    def paragraphs(container) -> Iterator:
        yield from container.paragraphs
        for table in getattr(container, "tables", []):
            for row in table.rows:
                for cell in row.cells:
                    yield from paragraphs(cell)

    visible: list[str] = []
    hidden: list[str] = []
    counts = {"hidden attribute": 0, "white text": 0, "tiny text": 0}
    for p in paragraphs(doc):
        vis, hid = [], []
        for run in p.runs:
            f = run.font
            reason = None
            if f.hidden:
                reason = "hidden attribute"
            elif f.size is not None and f.size < Pt(TINY_PT):
                reason = "tiny text"
            elif f.color is not None and f.color.rgb is not None and str(f.color.rgb) == "FFFFFF":
                reason = "white text"
            if reason:
                hid.append(run.text)
                if run.text.strip():
                    counts[reason] += len(run.text.strip())
            else:
                vis.append(run.text)
        if "".join(vis).strip():
            visible.append("".join(vis).strip())
        if "".join(hid).strip():
            hidden.append("".join(hid).strip())
    reasons = [f"{k}, {n} characters" for k, n in counts.items() if n]
    return ExtractedDocument("\n".join(visible), "\n".join(hidden), reasons)
