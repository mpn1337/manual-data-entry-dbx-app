"""Live Lakebase tests. Skipped unless PGHOST and MDE_LIVE_TESTS=1 are set (libpq env vars as the owner)."""

import os
from pathlib import Path

import psycopg
import pytest

from mde.config import load_tables, parse_tables
from mde.ddl import DestructiveChangeError
from mde.migrate import migrate

pytestmark = pytest.mark.skipif(
    not (os.environ.get("PGHOST") and os.environ.get("MDE_LIVE_TESTS") == "1"), reason="live Lakebase not configured"
)

TABLES = Path(__file__).parent.parent / "tables"


@pytest.fixture
def conn():
    with psycopg.connect(autocommit=True) as c:
        yield c


def test_migrate_twice_is_idempotent_and_seeds_only_once(conn):
    tables = load_tables(TABLES)
    migrate(conn, tables)
    assert migrate(conn, tables) == []
    assert conn.execute("SELECT count(*) FROM data_entry.currency").fetchone()[0] >= 1


def test_history_records_changes(conn):
    migrate(conn, load_tables(TABLES))
    conn.execute("UPDATE data_entry.currency SET description = description WHERE currency_code = 'EUR'")
    n = conn.execute("SELECT count(*) FROM data_entry.change_history WHERE table_name = 'currency'").fetchone()[0]
    assert n >= 1


def test_omitted_table_and_column_are_dropped_and_history_kept(conn):
    scratch = (
        "name: scratch_drop\naccess: {edit: [users]}\n"
        "columns:\n  - {name: code, type: text, nullable: false}\n  - {name: note, type: text}\n"
        "business_key: [code]\n"
    )
    tables = load_tables(TABLES)
    migrate(conn, [*tables, *parse_tables([scratch])])
    conn.execute("INSERT INTO data_entry.scratch_drop (code, note) VALUES ('a', 'x')")
    without_note = scratch.replace("  - {name: note, type: text}\n", "")
    migrate(conn, [*tables, *parse_tables([without_note])])
    cols = {
        r[0]
        for r in conn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = 'data_entry' "
            "AND table_name = 'scratch_drop'"
        )
    }
    assert "note" not in cols
    migrate(conn, tables)
    assert conn.execute("SELECT to_regclass('data_entry.scratch_drop')").fetchone()[0] is None
    n = conn.execute("SELECT count(*) FROM data_entry.change_history WHERE table_name = 'scratch_drop'").fetchone()[0]
    assert n >= 1


def test_lossy_type_change_with_unconvertible_rows_is_refused(conn):
    scratch = (
        "name: scratch_type\naccess: {edit: [users]}\n"
        "columns:\n  - {name: code, type: text, nullable: false}\n  - {name: qty, type: text}\n"
        "business_key: [code]\n"
    )
    tables = load_tables(TABLES)
    migrate(conn, [*tables, *parse_tables([scratch])])
    conn.execute("INSERT INTO data_entry.scratch_type (code, qty) VALUES ('a', 'not a number')")
    try:
        with pytest.raises(DestructiveChangeError, match="do not all convert"):
            migrate(
                conn, [*tables, *parse_tables([scratch.replace("name: qty, type: text", "name: qty, type: integer")])]
            )
    finally:
        migrate(conn, tables)
