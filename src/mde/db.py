"""Per-request, on-behalf-of-user Lakebase access (ADR 0002)."""

import hashlib
import os
import time
from datetime import datetime, timezone
from decimal import Decimal
import psycopg

from mde.config import Table
from mde.ddl import q, qt
from mde.edits import build_statements, describe_db_error, diff, validate
from mde.grid import select_sql


GROUP_TTL_SECONDS = 60
_group_cache: dict[str, tuple[float, list[str]]] = {}


def user_groups(host: str, token: str) -> list[str]:
    """Databricks groups of the token's user (SCIM), cached briefly to avoid a lookup on every callback."""
    key = hashlib.sha256(token.encode()).hexdigest()
    now = time.monotonic()
    hit = _group_cache.get(key)
    if hit and now - hit[0] < GROUP_TTL_SECONDS:
        return hit[1]
    from databricks.sdk import WorkspaceClient

    me = WorkspaceClient(host=host, token=token, auth_type="pat").current_user.me()
    groups = [g.display for g in me.groups or [] if g.display]
    for k in [k for k, (t, _) in _group_cache.items() if now - t >= GROUP_TTL_SECONDS]:
        del _group_cache[k]
    _group_cache[key] = (now, groups)
    return groups


def connect(role: str, token: str) -> psycopg.Connection:
    """Open a short-lived direct connection as the group role, with the user's token as password."""
    # Group roles can't use the PgBouncer pooler, so strip "-pooler" from the host.
    host = os.environ["PGHOST"].replace("-pooler", "")
    return psycopg.connect(
        host=host,
        port=os.environ.get("PGPORT", "5432"),
        dbname=os.environ["PGDATABASE"],
        user=role,
        password=token,
        sslmode="require",
        connect_timeout=10,
    )


def lookup_values(conn: psycopg.Connection, table: Table, tables: dict[str, Table]) -> dict[str, list]:
    """Non-deleted Business Key values of every Lookup target of `table`."""
    out: dict[str, list] = {}
    for c in table.columns:
        if c.lookup and c.lookup not in out:
            bk = tables[c.lookup].business_key[0]
            rows = conn.execute(
                f"SELECT {q(bk)} FROM {qt(c.lookup)} WHERE NOT is_deleted ORDER BY {q(bk)}"
            ).fetchall()
            out[c.lookup] = [_plain(r[0]) for r in rows]
    return out


def fetch_rows(table: Table, role: str, token: str, email: str, show_deleted: bool,
               tables: dict[str, Table] | None = None) -> tuple[list[dict], dict[str, list]]:
    with connect(role, token) as conn:
        with conn.transaction():
            conn.execute("SELECT set_config('app.user', %s, true)", (email,))
            cur = conn.execute(select_sql(table, show_deleted))
            names = [d.name for d in cur.description]
            rows = [dict(zip(names, (_plain(v) for v in row))) for row in cur.fetchall()]
            return rows, lookup_values(conn, table, tables or {})


def fetch_history(table: Table, row_id: int, role: str, token: str) -> list[dict]:
    from mde.history import HISTORY_SQL, history_lines

    with connect(role, token) as conn:
        cur = conn.execute(HISTORY_SQL, (table.name, row_id))
        names = [d.name for d in cur.description]
        return history_lines([dict(zip(names, r)) for r in cur.fetchall()])


def save_changes(table: Table, tables: dict[str, Table], role: str, token: str, email: str,
                 orig: dict[str, dict], current: dict[str, dict]) -> dict[str, list[str]]:
    """Validate and Save pending edits all-or-nothing. Returns per-row errors; empty means saved."""
    changes = diff(table, orig, current)
    if not changes:
        return {}
    with connect(role, token) as conn:
        lookups = {k: set(v) for k, v in lookup_values(conn, table, tables).items()}
        errors = validate(table, changes, orig, lookups)
        if errors:
            return errors
        key = None
        try:
            with conn.transaction():
                for stmt in build_statements(table, changes, email, datetime.now(timezone.utc)):
                    key = stmt.key
                    conn.execute(stmt.sql, stmt.params)
        except psycopg.Error as e:
            msg = describe_db_error(e.sqlstate, str(e).splitlines()[0] if str(e) else type(e).__name__)
            return {key or "": [msg]}
    return {}

def _plain(v):
    """JSON-friendly cell value."""
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, Decimal):
        return float(v)
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return str(v)
