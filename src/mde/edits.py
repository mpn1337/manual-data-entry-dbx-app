"""Pure edit logic: diff pending edits, validate them from config, and plan the Save statements."""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from mde.config import Column, Table
from mde.ddl import q, qt

Row = dict[str, Any]


@dataclass
class ChangeSet:
    inserts: list[tuple[str, Row]] = field(default_factory=list)  # (key, values)
    updates: list[tuple[str, int, Row]] = field(default_factory=list)  # (key, id, values)
    deletes: list[tuple[str, int]] = field(default_factory=list)  # (key, id) -> Soft Delete
    restores: list[tuple[str, int, Row]] = field(default_factory=list)  # (key, id, values) -> Restore and update

    def __bool__(self) -> bool:
        return bool(self.inserts or self.updates or self.deletes or self.restores)


@dataclass
class Statement:
    key: str | None  # row key the statement belongs to, for per-row error messages
    sql: str
    params: tuple


def _blank_to_none(v: Any) -> Any:
    return None if isinstance(v, str) and v.strip() == "" else v


def _user_values(table: Table, row: Row) -> Row:
    return {c.name: _blank_to_none(row.get(c.name)) for c in table.columns}


def diff(table: Table, orig: dict[str, Row], current: dict[str, Row]) -> ChangeSet:
    """Compare the grid's current rows with the rows as loaded. Keys: str(id) for saved rows, 'new-…' for new."""
    cs = ChangeSet()
    for key, row in current.items():
        if key not in orig:
            if not row.get("is_deleted"):
                cs.inserts.append((key, _user_values(table, row)))
            continue
        before = orig[key]
        if row.get("is_deleted") and not before.get("is_deleted"):
            cs.deletes.append((key, int(before["id"])))
        elif not row.get("is_deleted") and _user_values(table, row) != _user_values(table, before):
            cs.updates.append((key, int(before["id"]), _user_values(table, row)))
    return cs


def coerce(col: Column, value: Any) -> tuple[Any, str | None]:
    """Convert a grid value to the column's type. Returns (value, error message)."""
    value = _blank_to_none(value)
    if value is None:
        return None, None
    try:
        if col.type in ("integer", "bigint"):
            d = Decimal(str(value))
            if d != d.to_integral_value():
                raise ValueError
            return int(d), None
        if col.type == "numeric":
            return Decimal(str(value)), None
        if col.type == "boolean":
            if isinstance(value, bool):
                return value, None
            if str(value).lower() in ("true", "1", "yes"):
                return True, None
            if str(value).lower() in ("false", "0", "no"):
                return False, None
            raise ValueError
        if col.type == "date":
            return (value if isinstance(value, date) else date.fromisoformat(str(value)[:10])), None
        if col.type == "timestamp":
            return (value if isinstance(value, datetime) else datetime.fromisoformat(str(value))), None
    except (ValueError, InvalidOperation):
        return None, f"column '{col.name}': '{value}' is not a valid {col.type}"
    return str(value), None


def _coerced(table: Table, values: Row) -> tuple[Row, list[str]]:
    out, errors = {}, []
    for col in table.columns:
        v, err = coerce(col, values.get(col.name))
        out[col.name] = v
        if err:
            errors.append(err)
    return out, errors


def validate(table: Table, changes: ChangeSet, orig: dict[str, Row], lookups: dict[str, set]) -> dict[str, list[str]]:
    """Per-row error messages (row key -> messages). Empty means the batch may be saved."""
    errors: dict[str, list[str]] = {}
    seen_keys: set[tuple] = set()

    def add(key: str, msg: str) -> None:
        errors.setdefault(key, []).append(msg)

    for key, values in [*((k, v) for k, v in changes.inserts), *((k, v) for k, _, v in changes.updates)]:
        coerced, type_errors = _coerced(table, values)
        for msg in type_errors:
            add(key, msg)
        for col in table.columns:
            v = coerced[col.name]
            if not any(f"column '{col.name}': '" in m and "is not a valid" in m for m in type_errors):
                msg = col.check(v)
                if msg:
                    add(key, msg)
            if v is not None and col.lookup and v not in lookups.get(col.lookup, set()):
                add(key, f"column '{col.name}': '{v}' is not an existing (non-deleted) {col.lookup} value")
        bk = tuple(coerced[k] for k in table.business_key)
        if key in orig:
            old, _ = _coerced(table, _user_values(table, orig[key]))
            if bk != tuple(old[k] for k in table.business_key):
                add(key, "Business key cannot be changed after the row is created")
        else:
            if bk in seen_keys:
                add(key, "Duplicate business key in this batch")
            seen_keys.add(bk)
    return errors


def blocked_deletes(changes: ChangeSet, in_use: dict[int, dict[str, int]]) -> dict[str, list[str]]:
    """Soft Deletes of rows still referenced by non-deleted rows elsewhere (row id -> table -> count)."""
    errors: dict[str, list[str]] = {}
    for key, row_id in changes.deletes:
        for ref_table, n in in_use.get(row_id, {}).items():
            errors.setdefault(key, []).append(f"Cannot delete: still used by {n} row(s) in {ref_table}")
    return errors


def by_column(table: Table, errors: dict[str, list[str]]) -> tuple[dict[str, dict[str, str]], dict[str, list[str]]]:
    """Split row errors into per-column messages (row key -> column -> message) and the unattributable rest."""
    cols: dict[str, dict[str, str]] = {}
    rest: dict[str, list[str]] = {}
    names = [c.name for c in table.columns]
    for key, msgs in errors.items():
        cols[key] = {}
        for m in msgs:
            col = next((n for n in names if m.startswith(f"column '{n}'")), None)
            if col:
                cols[key][col] = f"{cols[key][col]}; {m}" if col in cols[key] else m
            else:
                rest.setdefault(key, []).append(m)
    return cols, rest


def clear_cell_error(row: Row, column: str) -> Row:
    """Clear the error mark from an edited cell."""
    if "_errors" not in row:
        return row
    return {**row, "_errors": {k: v for k, v in row["_errors"].items() if k != column}}


def build_statements(
    table: Table, changes: ChangeSet, user: str, now: datetime, import_batch: str | None = None
) -> list[Statement]:
    """Statements to run in one transaction. recorded_at/recorded_by are set by the application.

    `import_batch` tags every Change History row written by the transaction as part of one Import.
    """
    stmts = [Statement(None, "SELECT set_config('app.user', %s, true)", (user,))]
    if import_batch:
        stmts.append(Statement(None, "SELECT set_config('app.import_batch', %s, true)", (import_batch,)))
    names = [c.name for c in table.columns]
    for key, values in changes.inserts:
        coerced, _ = _coerced(table, values)
        cols = [*names, "recorded_at", "recorded_by"]
        placeholders = ", ".join(["%s"] * len(cols))
        col_list = ", ".join(q(c) for c in cols)
        stmts.append(
            Statement(
                key,
                f"INSERT INTO {qt(table.name)} ({col_list}) VALUES ({placeholders})",
                (*(coerced[n] for n in names), now, user),
            )
        )
    for key, row_id, values in changes.updates:
        coerced, _ = _coerced(table, values)
        sets = [*names, "recorded_at", "recorded_by"]
        stmts.append(
            Statement(
                key,
                f"UPDATE {qt(table.name)} SET {', '.join(q(c) + ' = %s' for c in sets)} WHERE {q('id')} = %s",
                (*(coerced[n] for n in names), now, user, row_id),
            )
        )
    for key, row_id, values in changes.restores:
        coerced, _ = _coerced(table, values)
        sets = [*names, "recorded_at", "recorded_by"]
        stmts.append(
            Statement(
                key,
                f"UPDATE {qt(table.name)} SET {', '.join(q(c) + ' = %s' for c in sets)}, "
                f"{q('is_deleted')} = false WHERE {q('id')} = %s",
                (*(coerced[n] for n in names), now, user, row_id),
            )
        )
    for key, row_id in changes.deletes:
        delete_stmt = (
            f"UPDATE {qt(table.name)} SET {q('is_deleted')} = true, "
            f"{q('recorded_at')} = %s, {q('recorded_by')} = %s WHERE {q('id')} = %s"
        )
        stmts.append(
            Statement(
                key,
                delete_stmt,
                (now, user, row_id),
            )
        )
    return stmts


def describe_db_error(sqlstate: str | None, message: str) -> str:
    return {
        "42501": "You have read-only access to this table",
        "23505": "A row with this business key already exists (it may be soft-deleted)",
        "23503": "A lookup value does not exist in the referenced table",
        "23502": "A required value is missing",
        "23514": "A value breaks a database check constraint",
    }.get(sqlstate or "", f"Database error: {message}")
