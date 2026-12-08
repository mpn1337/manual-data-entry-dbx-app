"""Reads and writes of Managed Table data, one short-lived connection per request (ADR 0002)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import psycopg

from mde.config import Table
from mde.ddl import q, qt
from mde.edits import blocked_deletes, build_statements, describe_db_error, diff, validate
from mde.grid import select_sql
from mde.history import HISTORY_SQL, history_lines
from mde.importing import ImportPreview, stale_ids
from mde.infra.lakebase import connect


def lookup_values(conn: psycopg.Connection, table: Table, tables: dict[str, Table]) -> dict[str, list]:
    """Non-deleted Business Key values of every Lookup target of `table`."""
    out: dict[str, list] = {}
    for c in table.columns:
        if c.lookup and c.lookup not in out:
            bk = tables[c.lookup].business_key[0]
            rows = conn.execute(f"SELECT {q(bk)} FROM {qt(c.lookup)} WHERE NOT is_deleted ORDER BY {q(bk)}").fetchall()
            out[c.lookup] = [_plain(r[0]) for r in rows]
    return out


def fetch_rows(
    table: Table, role: str, token: str, email: str, show_deleted: bool, tables: dict[str, Table] | None = None
) -> tuple[list[dict], dict[str, list]]:
    with connect(role, token) as conn, conn.transaction():
        conn.execute("SELECT set_config('app.user', %s, true)", (email,))
        cur = conn.execute(select_sql(table, show_deleted))
        names = [d.name for d in cur.description]
        rows = [dict(zip(names, (_plain(v) for v in row))) for row in cur.fetchall()]
        return rows, lookup_values(conn, table, tables or {})


def fetch_import_context(
    table: Table, role: str, token: str, email: str, tables: dict[str, Table]
) -> tuple[dict[str, dict], dict[str, set]]:
    """Typed current rows (including soft-deleted) keyed by str(id), plus Lookup sets, for classifying an Import."""
    with connect(role, token) as conn, conn.transaction():
        conn.execute("SELECT set_config('app.user', %s, true)", (email,))
        cur = conn.execute(select_sql(table, True))
        names = [d.name for d in cur.description]
        rows = {}
        for values in cur.fetchall():
            row = dict(zip(names, values))
            row["recorded_at"] = _plain(row.get("recorded_at"))
            rows[str(row["id"])] = row
        return rows, {k: set(v) for k, v in lookup_values(conn, table, tables).items()}


def fetch_history(table: Table, row_id: int, role: str, token: str) -> list[dict]:
    with connect(role, token) as conn:
        cur = conn.execute(HISTORY_SQL, (table.name, row_id))
        names = [d.name for d in cur.description]
        return history_lines([dict(zip(names, r)) for r in cur.fetchall()])


def reference_counts(conn: psycopg.Connection, table: Table, tables: dict[str, Table], ids: list[int]) -> dict:
    """Non-deleted rows in other tables that look up the given rows of `table`: id -> referencing table -> count."""
    out: dict[int, dict[str, int]] = {}
    if not ids:
        return out
    bk = table.business_key[0]
    for t in tables.values():
        for c in t.columns:
            if c.lookup != table.name:
                continue
            sql = (
                f"SELECT p.id, count(*) FROM {qt(t.name)} r JOIN {qt(table.name)} p ON p.{q(bk)} = r.{q(c.name)} "
                f"WHERE NOT r.is_deleted AND p.id = ANY(%s) GROUP BY p.id"
            )
            for row_id, n in conn.execute(sql, (ids,)).fetchall():
                out.setdefault(row_id, {})[t.name] = out.get(row_id, {}).get(t.name, 0) + n
    return out


def save_changes(
    table: Table,
    tables: dict[str, Table],
    role: str,
    token: str,
    email: str,
    orig: dict[str, dict],
    current: dict[str, dict],
) -> dict[str, list[str]]:
    """Validate and Save pending edits all-or-nothing. Returns per-row errors; empty means saved."""
    changes = diff(table, orig, current)
    if not changes:
        return {}
    with connect(role, token) as conn:
        lookups = {k: set(v) for k, v in lookup_values(conn, table, tables).items()}
        errors = validate(table, changes, orig, lookups)
        for key, msgs in blocked_deletes(
            changes, reference_counts(conn, table, tables, [i for _, i in changes.deletes])
        ).items():
            errors.setdefault(key, []).extend(msgs)
        if errors:
            return errors
        key = None
        try:
            with conn.transaction():
                for stmt in build_statements(table, changes, email, datetime.now(UTC)):
                    key = stmt.key
                    conn.execute(stmt.sql, stmt.params)
        except psycopg.Error as e:
            msg = describe_db_error(e.sqlstate, str(e).splitlines()[0] if str(e) else type(e).__name__)
            return {key or "": [msg]}
    return {}


def apply_import(
    table: Table, role: str, token: str, email: str, import_preview: ImportPreview, batch_id: str | None = None
) -> list[str]:
    """Apply an Import Preview's ChangeSet as one atomic Save. Returns error messages; empty means applied."""
    if role not in table.access.edit:
        return ["You have read-only access to this table"]
    if import_preview.blocked:
        return ["The Import has invalid rows and cannot be applied"]
    if not import_preview.changes:
        return []
    batch = batch_id or str(uuid.uuid4())
    key = None
    try:
        with connect(role, token) as conn, conn.transaction():
            if import_preview.versions:
                ids = list(import_preview.versions)
                rows = conn.execute(
                    f"SELECT {q('id')}, {q('recorded_at')} FROM {qt(table.name)} WHERE {q('id')} = ANY(%s) FOR UPDATE",
                    (ids,),
                ).fetchall()
                if stale_ids(import_preview.versions, {r[0]: _plain(r[1]) for r in rows}):
                    return ["Rows changed since the preview. Please upload the file again."]
            for stmt in build_statements(table, import_preview.changes, email, datetime.now(UTC), batch):
                key = stmt.key
                conn.execute(stmt.sql, stmt.params)
    except psycopg.Error as e:
        msg = describe_db_error(e.sqlstate, str(e).splitlines()[0] if str(e) else type(e).__name__)
        return [f"{msg} (row {key})" if key else msg]
    return []


def _plain(v):
    """JSON-friendly cell value."""
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, Decimal):
        return float(v)
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return str(v)
