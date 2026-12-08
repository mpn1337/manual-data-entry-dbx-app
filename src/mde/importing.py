"""Pure import logic: parse an Excel file and classify its rows against the current rows as an Import Preview."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from io import BytesIO
from typing import Any

from openpyxl import Workbook, load_workbook

from mde.config import Column, Table
from mde.edits import ChangeSet, Row, coerce, validate


@dataclass
class ChangedRow:
    key: str
    id: int
    values: Row
    changes: dict[str, tuple[Any, Any]]  # column -> (old, new)


@dataclass
class RestoredRow:
    key: str
    id: int
    values: Row
    changes: dict[str, tuple[Any, Any]]  # column -> (old, new); empty when only restored


MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10_000


@dataclass
class InvalidRow:
    row: int  # spreadsheet row number (0 for file-level problems)
    reason: str
    key: str = ""  # Business Key of the row, blank when unknown


@dataclass
class ImportPreview:
    new: list[Row] = field(default_factory=list)
    changed: list[ChangedRow] = field(default_factory=list)
    unchanged: list[Row] = field(default_factory=list)
    restored: list[RestoredRow] = field(default_factory=list)
    versions: dict[int, Any] = field(default_factory=dict)  # row id -> recorded_at seen, for stale detection
    warnings: list[str] = field(default_factory=list)
    changes: ChangeSet = field(default_factory=ChangeSet)
    invalid: list[InvalidRow] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        """Any Invalid row blocks the whole Import; a blocked preview has an empty ChangeSet."""
        return bool(self.invalid)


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
    if error:
        return v
    if isinstance(value, datetime) and value.tzinfo is None:  # timestamps are stored as timestamptz
        return value.replace(tzinfo=UTC)
    return value


def _is_null_token(v: Any) -> bool:
    return isinstance(v, str) and v.strip().lower() == "null"


def _is_blank(v: Any) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def key_text(values: tuple) -> str:
    return " \u00b7 ".join(str(v) for v in values)


def invalid_rows_xlsx(invalid: list[InvalidRow]) -> bytes:
    """Excel file listing each Invalid row's row number, Business Key and reason; text is never a formula."""
    wb = Workbook()
    ws = wb.active
    ws.append(["Row", "Key", "Reason"])
    for i in invalid:
        ws.append([i.row or None, i.key or None, i.reason])
        for cell in ws[ws.max_row][1:]:
            if isinstance(cell.value, str):
                cell.data_type = "s"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def preview(table: Table, xlsx_bytes: bytes, current_rows: dict[str, Row], lookups: dict[str, set]) -> ImportPreview:
    """Classify the rows of the first sheet as New, Changed, Unchanged or Invalid by Business Key."""
    out = ImportPreview()
    if len(xlsx_bytes) > MAX_BYTES:
        out.invalid.append(InvalidRow(0, f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB"))
        return out
    try:
        sheet = load_workbook(BytesIO(xlsx_bytes), read_only=True, data_only=True).worksheets[0]
    except Exception:
        out.invalid.append(InvalidRow(0, "The file is not a valid .xlsx workbook"))
        return out
    rows = sheet.iter_rows(values_only=True)
    first = next(rows, None)
    if first is None:
        out.invalid.append(InvalidRow(0, "The file is empty"))
        return out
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
        out.invalid.append(InvalidRow(0, f"Missing Business Key column(s): {', '.join(missing)}"))
        return out

    def key_of(row: Row) -> tuple:
        return tuple(row[k] for k in table.business_key)

    existing = {key_of(r): (k, r) for k, r in current_rows.items()}
    seen: dict[tuple, int] = {}
    keys: dict[str, str] = {}
    checks = ChangeSet()  # every row's final values, validated with the manual-edit rules
    parsed: list[tuple[Row, Row | None, str | None]] = []  # (given, current row, its key)
    data_rows = 0
    for line, raw in enumerate(rows, start=2):
        if all(_is_blank(v) for v in raw):
            continue
        data_rows += 1
        if data_rows > MAX_ROWS:
            out.invalid.append(InvalidRow(0, f"The file has more than {MAX_ROWS} rows"))
            return out
        given: Row = {}
        for name, i in index.items():
            v = raw[i] if i < len(raw) else None
            if _is_null_token(v):
                given[name] = None
            elif not _is_blank(v):
                given[name] = _convert(cols[name], v)
        if any(given.get(k) is None for k in table.business_key):
            out.invalid.append(InvalidRow(line, "Business Key is blank or NULL"))
            continue
        bk = key_of(given)
        if bk in seen:
            out.invalid.append(InvalidRow(line, f"Duplicate Business Key (also on row {seen[bk]})", key_text(bk)))
            continue
        seen[bk] = line
        hit = existing.get(bk)
        cur = hit[1] if hit else {}
        # a blank cell keeps the current value on a matched row and is NULL on a new row
        values = {c.name: given[c.name] if c.name in given else cur.get(c.name) for c in table.columns}
        checks.updates.append((str(line), 0, values))
        keys[str(line)] = key_text(bk)
        parsed.append((given, hit[1] if hit else None, hit[0] if hit else None))
    for line, msgs in validate(table, checks, {}, lookups).items():
        out.invalid += [InvalidRow(int(line), m, keys.get(line, "")) for m in msgs]
    out.invalid.sort(key=lambda i: i.row)
    if out.blocked:
        return out

    for given, cur, key in parsed:
        if cur is None:
            values = {c.name: given.get(c.name) for c in table.columns}
            out.new.append(values)
            out.changes.inserts.append((f"import-{len(out.new)}", values))
            continue
        diffs = {n: (cur.get(n), v) for n, v in given.items() if cur.get(n) != v}
        if cur.get("is_deleted"):
            values = {c.name: given.get(c.name, cur.get(c.name)) for c in table.columns}
            out.restored.append(RestoredRow(key, int(cur["id"]), values, diffs))
            out.changes.restores.append((key, int(cur["id"]), values))
            out.versions[int(cur["id"])] = cur.get("recorded_at")
            continue
        if not diffs:
            out.unchanged.append(cur)
            continue
        values = {c.name: given.get(c.name, cur.get(c.name)) for c in table.columns}
        out.changed.append(ChangedRow(key, int(cur["id"]), values, diffs))
        out.changes.updates.append((key, int(cur["id"]), values))
        out.versions[int(cur["id"])] = cur.get("recorded_at")
    return out


def stale_ids(seen: dict[int, Any], actual: dict[int, Any]) -> list[int]:
    """Ids of rows whose version changed (or that vanished) between the Import Preview and now."""
    return sorted(i for i, v in seen.items() if i not in actual or str(actual[i]) != str(v))


def fingerprint(p: ImportPreview) -> dict:
    """JSON-friendly identity of a preview, to detect that the data under it changed before it is applied."""
    return {
        "new": len(p.new),
        "changed": [c.key for c in p.changed],
        "restored": [r.key for r in p.restored],
        "versions": {str(i): str(v) for i, v in p.versions.items()},
    }
