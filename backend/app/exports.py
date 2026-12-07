"""CSV and Excel export. Every text cell is neutralised against spreadsheet formula injection:
a resume could contain `=HYPERLINK(...)` as its name or skills."""

import csv
import io
from typing import Any

from openpyxl import Workbook

_DANGEROUS = ("=", "+", "-", "@", "\t", "\r", "\n")


def safe_cell(value: Any) -> Any:
    """Text starting with a formula character gets a leading apostrophe-style quote."""
    if isinstance(value, str):
        stripped = value.lstrip()
        if stripped.startswith(_DANGEROUS) or value.startswith(_DANGEROUS):
            return "'" + value
        return value
    return value


def to_csv(header: list[str], rows: list[list[Any]]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([safe_cell(h) for h in header])
    for r in rows:
        w.writerow([safe_cell(c) for c in r])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")  # BOM so Excel reads UTF-8


def to_xlsx(sheets: dict[str, tuple[list[str], list[list[Any]]]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for name, (header, rows) in sheets.items():
        ws = wb.create_sheet(name[:31])
        ws.append([safe_cell(h) for h in header])
        for r in rows:
            ws.append([safe_cell(c) for c in r])
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = "s"  # never let a cell be parsed as a formula
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
