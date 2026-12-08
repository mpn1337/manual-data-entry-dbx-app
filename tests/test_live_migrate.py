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


def test_destructive_diff_is_refused(conn):
    tables = load_tables(TABLES)
    migrate(conn, tables)
    changed = parse_tables(
        [
            "name: currency\naccess: {edit: [users]}\n"
            "columns:\n  - {name: currency_code, type: text, nullable: false}\n"
            "business_key: [currency_code]\n"
        ]
    )
    with pytest.raises(DestructiveChangeError):
        migrate(conn, changed)
