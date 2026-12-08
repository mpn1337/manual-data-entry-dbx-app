"""migrate CLI: apply table configuration to Lakebase (run as the owning service principal).

Connection uses the standard libpq environment variables (PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD, PGSSLMODE).
"""

import argparse
import os
import sys
from pathlib import Path

import psycopg
from psycopg import sql

from mde.config import ConfigError, Table, load_tables
from mde.ddl import SCHEMA, DestructiveChangeError, ExistingSchema, plan, q, qt


def introspect(conn: psycopg.Connection) -> ExistingSchema:
    rows = conn.execute(
        "SELECT table_name, column_name, data_type, is_nullable FROM information_schema.columns "
        "WHERE table_schema = %s ORDER BY table_name, ordinal_position",
        (SCHEMA,),
    ).fetchall()
    existing: ExistingSchema = {}
    for table, column, data_type, nullable in rows:
        existing.setdefault(table, {})[column] = (data_type, nullable == "YES")
    return existing


def seed(conn: psycopg.Connection, tables: list[Table]) -> list[str]:
    seeded = []
    for t in tables:
        if not t.seed:
            continue
        inserted = 0
        for row in t.seed:
            cols = list(row)
            cur = conn.execute(
                sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT ({}) DO NOTHING").format(
                    sql.SQL(qt(t.name)),
                    sql.SQL(", ").join(sql.SQL(q(c)) for c in cols),
                    sql.SQL(", ").join(sql.Placeholder() for _ in cols),
                    sql.SQL(", ").join(sql.SQL(q(k)) for k in t.business_key),
                ),
                [row[c] for c in cols],
            )
            inserted += cur.rowcount
        if inserted:
            seeded.append(t.name)
    return seeded


class LiveData:
    """DataProbe backed by the stored rows."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self.conn = conn

    def converts(self, table: str, column: str, sql_type: str) -> bool:
        query = (
            f"SELECT 1 FROM {qt(table)} WHERE {q(column)} IS NOT NULL "
            f"AND NOT pg_input_is_valid({q(column)}::text, %s) LIMIT 1"
        )
        return self.conn.execute(query, (sql_type,)).fetchone() is None

    def has_nulls(self, table: str, column: str) -> bool:
        return self.conn.execute(f"SELECT 1 FROM {qt(table)} WHERE {q(column)} IS NULL LIMIT 1").fetchone() is not None


def introspect_lookups(conn: psycopg.Connection) -> list[tuple[str, str, str]]:
    """Foreign keys between Managed Tables as (table, column, looked-up table)."""
    rows = conn.execute(
        "SELECT c.conrelid::regclass::text, a.attname, c.confrelid::regclass::text FROM pg_constraint c "
        "JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY (c.conkey) "
        "WHERE c.contype = 'f' AND c.connamespace = %s::regnamespace",
        (q(SCHEMA),),
    ).fetchall()
    return [(_bare(t), col, _bare(target)) for t, col, target in rows]


def _bare(regclass: str) -> str:
    return regclass.rsplit(".", 1)[-1].strip('"')


def plan_live(conn: psycopg.Connection, tables: list[Table]) -> list[str]:
    return plan(tables, introspect(conn), LiveData(conn), introspect_lookups(conn))


def migrate(conn: psycopg.Connection, tables: list[Table]) -> list[str]:
    """Apply the config in one transaction. Returns the names of tables that were seeded."""
    with conn.transaction():
        for statement in plan_live(conn, tables):
            conn.execute(statement)
        return seed(conn, tables)


def use_app_credentials() -> None:
    """On Databricks Apps with no password set, authenticate as the app service principal via OAuth."""
    if os.environ.get("PGPASSWORD") or not os.environ.get("DATABRICKS_CLIENT_ID"):
        return
    from databricks.sdk import WorkspaceClient

    header = WorkspaceClient().config.authenticate()["Authorization"]
    os.environ["PGPASSWORD"] = header.removeprefix("Bearer ")
    os.environ.setdefault("PGUSER", os.environ["DATABRICKS_CLIENT_ID"])
    os.environ["PGSSLMODE"] = "require"


def main(argv: list[str] | None = None) -> int:
    use_app_credentials()
    parser = argparse.ArgumentParser(prog="migrate", description=__doc__)
    parser.add_argument("--tables", type=Path, default=Path("tables"), help="directory with table YAML files")
    parser.add_argument("--dry-run", action="store_true", help="print the planned SQL and exit")
    args = parser.parse_args(argv)
    try:
        tables = load_tables(args.tables)
        if args.dry_run:
            with psycopg.connect(autocommit=True) as conn:
                print(";\n".join(plan_live(conn, tables)) + ";")
            return 0
        with psycopg.connect(autocommit=True) as conn:
            seeded = migrate(conn, tables)
    except (ConfigError, DestructiveChangeError) as e:
        print(f"migrate refused: {e}", file=sys.stderr)
        return 1
    print(f"migrated {len(tables)} table(s); seeded: {', '.join(seeded) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
