"""Per-request, on-behalf-of-user Lakebase access (ADR 0002)."""

import os
from decimal import Decimal
import psycopg

from mde.config import Table
from mde.grid import select_sql


def user_groups(host: str, token: str) -> list[str]:
    from databricks.sdk import WorkspaceClient

    me = WorkspaceClient(host=host, token=token, auth_type="pat").current_user.me()
    return [g.display for g in me.groups or [] if g.display]


def fetch_rows(table: Table, role: str, token: str, email: str, show_deleted: bool) -> list[dict]:
    """Open a short-lived direct connection as the group role, with the user's token as password."""
    # Group roles can't use the PgBouncer pooler, so strip "-pooler" from the host.
    host = os.environ["PGHOST"].replace("-pooler", "")
    with psycopg.connect(
        host=host,
        port=os.environ.get("PGPORT", "5432"),
        dbname=os.environ["PGDATABASE"],
        user=role,
        password=token,
        sslmode="require",
        connect_timeout=10,
    ) as conn:
        with conn.transaction():
            conn.execute("SELECT set_config('app.user', %s, true)", (email,))
            cur = conn.execute(select_sql(table, show_deleted))
            names = [d.name for d in cur.description]
            return [dict(zip(names, (_plain(v) for v in row))) for row in cur.fetchall()]


def _plain(v):
    """JSON-friendly cell value."""
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, Decimal):
        return float(v)
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return str(v)
