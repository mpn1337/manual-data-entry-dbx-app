"""Pure import logic: parse an Excel file and classify its rows against the current rows as an Import Preview."""

from dataclasses import dataclass, field
from datetime import datetime
from io import BytesIO
from typing import Any

from openpyxl import Workbook, load_workbook

from mde.config import Column, Table
from mde.edits import ChangeSet, Row, coerce


@dataclass
class ChangedRow:
    key: str
    id: int
    values: Row
    changes: dict[str, tuple[Any, Any]]  # column -> (old, new)


@dataclass
class ImportPreview:
    new: list[Row] = field(default_factory=list)
    changed: list[ChangedRow] = field(default_factory=list)
    unchanged: list[Row] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    changes: ChangeSet = field(default_factory=ChangeSet)


def _workbook(table: Table, rows: list[Row]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = table.name[:31]
    ws.append([c.name for c in table.columns])
    for row in rows:
        ws.append([row.get(c.name) for c in table.columns])
        for cell in ws[ws.max_row]:
            if cell.data_type == "f":
                cell.data_type = "s"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_template(table: Table) -> bytes:
    """Empty workbook with a header row for the User-managed columns."""
    return _workbook(table, [])


def build_export(table: Table, rows: list[Row]) -> bytes:
    """Workbook of the current (not deleted) rows that can be edited and re-imported."""
    return _workbook(table, [r for r in rows if not r.get("is_deleted")])


def _text(v: Any) -> Any:
    return v.strip() if isinstance(v, str) else v


def _convert(col: Column, v: Any) -> Any:
    """Convert a cell for comparison; unconvertible values stay raw so validation, not the import, rejects them."""
    v = _text(v)
    if col.type == "text" and v is not None and not isinstance(v, str):
        return str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)
    if col.type == "date" and isinstance(v, datetime):
        return v.date()
    value, error = coerce(col, v)
    return v if error else value


def _is_null_token(v: Any) -> bool:
    return isinstance(v, str) and v.strip().lower() == "null"


def _is_blank(v: Any) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def preview(table: Table, xlsx_bytes: bytes, current_rows: dict[str, Row], lookups: dict[str, set]) -> ImportPreview:
    """Classify the rows of the first sheet as New, Changed or Unchanged by Business Key."""
    out = ImportPreview()
    sheet = load_workbook(BytesIO(xlsx_bytes), read_only=True, data_only=True).worksheets[0]
    rows = sheet.iter_rows(values_only=True)
    first = next(rows, None)
    if first is None:
        raise ValueError("The file is empty")
    headers = [str(h).strip() if h is not None else "" for h in first]
    cols = {c.name: c for c in table.columns}
    index = {h: i for i, h in enumerate(headers) if h in cols}
    system = {"id", "is_deleted", "recorded_at", "recorded_by"}
    out.warnings += [
        f"Column '{h}' is {'managed by the system' if h in system else 'unknown'} and ignored"
        for h in headers
        if h and h not in cols
    ]
    missing = [k for k in table.business_key if k not in index]
    if missing:
        raise ValueError(f"Missing Business Key column(s): {', '.join(missing)}")

    def key_of(row: Row) -> tuple:
        return tuple(row[k] for k in table.business_key)

    existing = {key_of(r): (k, r) for k, r in current_rows.items()}
    for line, raw in enumerate(rows, start=2):
        if all(_is_blank(v) for v in raw):
            continue
        given: Row = {}
        for name, i in index.items():
            v = raw[i] if i < len(raw) else None
            if _is_null_token(v):
                given[name] = None
            elif not _is_blank(v):
                given[name] = _convert(cols[name], v)
        if any(given.get(k) is None for k in table.business_key):
            out.warnings.append(f"Row {line}: Business Key is blank, row skipped")
            continue
        hit = existing.get(key_of(given))
        if hit is None:
            values = {c.name: given.get(c.name) for c in table.columns}
            out.new.append(values)
            out.changes.inserts.append((f"import-{len(out.new)}", values))
            continue
        key, cur = hit
        diffs = {n: (cur.get(n), v) for n, v in given.items() if cur.get(n) != v}
        if not diffs:
            out.unchanged.append(cur)
            continue
        values = {c.name: given.get(c.name, cur.get(c.name)) for c in table.columns}
        out.changed.append(ChangedRow(key, int(cur["id"]), values, diffs))
        out.changes.updates.append((key, int(cur["id"]), values))
    return out
