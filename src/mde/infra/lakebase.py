"""Lakebase (Postgres) connections, on behalf of the user (ADR 0002)."""

import os

import psycopg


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
