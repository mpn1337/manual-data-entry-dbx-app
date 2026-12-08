from datetime import UTC, datetime

from mde.config import parse_tables
from mde.edits import build_statements, describe_db_error, diff, validate

CURRENCY, FX = parse_tables(
    [
        """
name: fx
access: {read: [r], edit: [e]}
columns:
  - {name: currency_code, type: text, nullable: false, lookup: currency}
  - {name: year, type: integer, nullable: false, min: 2000, max: 2100}
  - {name: rate, type: numeric, nullable: false, min: 0}
  - {name: comment, type: text}
business_key: [currency_code, year]
""",
        """
name: currency
access: {read: [r], edit: [e]}
columns:
  - {name: currency_code, type: text, nullable: false, regex: '^[A-Z]{3}$'}
business_key: [currency_code]
""",
    ]
)
LOOKUPS = {"currency": {"EUR", "USD"}}
NOW = datetime(2027, 1, 1, tzinfo=UTC)


def row(key, code="EUR", year=2027, rate=1.0, comment=None, **extra):
    return {
        "_key": key,
        "id": None if key.startswith("new") else int(key),
        "currency_code": code,
        "year": year,
        "rate": rate,
        "comment": comment,
        "is_deleted": False,
        **extra,
    }


def test_diff_classifies_inserts_updates_and_soft_deletes():
    orig = {"1": row("1"), "2": row("2", year=2028), "3": row("3", year=2029)}
    current = {
        "1": row("1"),  # untouched
        "2": row("2", year=2028, rate=2.0),
        "3": row("3", year=2029, is_deleted=True),
        "new-a": row("new-a", code="USD"),
    }
    changes = diff(FX, orig, current)
    assert [k for k, _ in changes.inserts] == ["new-a"]
    assert [k for k, _, _ in changes.updates] == ["2"]
    assert changes.deletes == [("3", 3)]


def test_new_row_that_is_deleted_again_is_dropped_and_reverted_edit_is_not_a_change():
    orig = {"1": row("1")}
    current = {"1": row("1", rate=5.0), "new-a": row("new-a", is_deleted=True)}
    current["1"]["rate"] = 1.0
    changes = diff(FX, orig, current)
    assert not (changes.inserts or changes.updates or changes.deletes)


def test_validation_reports_per_row_messages_from_config_rules():
    orig = {"1": row("1")}
    current = {"1": row("1"), "new-a": row("new-a", code="GBP", year=1999, rate=-1), "new-b": row("new-b", rate=None)}
    errors = validate(FX, diff(FX, orig, current), orig, LOOKUPS)
    assert set(errors) == {"new-a", "new-b"}
    joined = " | ".join(errors["new-a"])
    assert "year" in joined and "rate" in joined and "currency_code" in joined  # min, min, lookup
    assert any("rate" in m and "not nullable" in m for m in errors["new-b"])


def test_business_key_cannot_change_after_create_and_must_be_unique_in_batch():
    orig = {"1": row("1")}
    current = {"1": row("1", year=2030), "new-a": row("new-a", code="USD"), "new-b": row("new-b", code="USD")}
    errors = validate(FX, diff(FX, orig, current), orig, LOOKUPS)
    assert any("business key" in m.lower() for m in errors["1"])
    assert any("duplicate" in m.lower() for m in errors["new-b"])
    assert "new-a" not in errors


def test_soft_delete_is_blocked_while_other_rows_still_reference_it():
    from mde.edits import blocked_deletes

    orig = {"1": row("1"), "2": row("2", code="USD")}
    current = {"1": row("1", is_deleted=True), "2": row("2", code="USD", is_deleted=True)}
    in_use = {1: {"fx": 2}}  # row id -> referencing table -> non-deleted row count
    errors = blocked_deletes(diff(CURRENCY, orig, current), in_use)
    assert list(errors) == ["1"]
    assert "fx" in errors["1"][0] and "2" in errors["1"][0]


def test_text_numbers_are_coerced_before_checks():
    orig = {}
    current = {"new-a": row("new-a", year="2027", rate="1.5")}
    assert validate(FX, diff(FX, orig, current), orig, LOOKUPS) == {}


def test_statements_set_user_then_apply_all_changes_with_recorded_columns():
    orig = {"2": row("2", year=2028), "3": row("3", year=2029)}
    current = {
        "2": row("2", year=2028, rate=2.0),
        "3": row("3", year=2029, is_deleted=True),
        "new-a": row("new-a", code="USD", comment=""),
    }
    stmts = build_statements(FX, diff(FX, orig, current), "me@x.com", NOW)
    assert stmts[0].key is None and "app.user" in stmts[0].sql and stmts[0].params == ("me@x.com",)
    kinds = [s.sql.split()[0] for s in stmts[1:]]
    assert sorted(kinds) == ["INSERT", "UPDATE", "UPDATE"]
    insert = next(s for s in stmts if s.sql.startswith("INSERT"))
    assert insert.key == "new-a" and "me@x.com" in insert.params and None in insert.params  # '' -> NULL
    delete = next(s for s in stmts if s.key == "3")
    assert "is_deleted" in delete.sql and delete.params[-1] == 3


def test_database_errors_map_to_readable_messages():
    assert "read-only" in describe_db_error("42501", "permission denied for table x").lower()
    assert "already exists" in describe_db_error("23505", "dup").lower()
    assert "lookup" in describe_db_error("23503", "fk").lower()
    assert describe_db_error("XX000", "boom") == "Database error: boom"


def test_row_errors_are_keyed_by_column_with_unattributable_ones_left_over():
    from mde.edits import by_column

    orig = {"1": row("1")}
    current = {"1": row("1", year=2030), "new-a": row("new-a", code="GBP", year=1999)}
    errors = validate(FX, diff(FX, orig, current), orig, LOOKUPS)
    cols, rest = by_column(FX, errors)
    assert set(cols["new-a"]) == {"currency_code", "year"}
    assert "2000" in cols["new-a"]["year"]
    assert cols["1"] == {} and any("business key" in m.lower() for m in rest["1"])
    assert "new-a" not in rest


def test_editing_a_cell_clears_only_its_error_mark():
    from mde.edits import clear_cell_error

    r = {"_errors": {"year": "bad", "rate": "bad"}}
    assert clear_cell_error(r, "year")["_errors"] == {"rate": "bad"}
    assert clear_cell_error({}, "year") == {}


def test_import_batch_marker_and_restore_statement():
    from mde.edits import ChangeSet

    vals = {"currency_code": "NOK", "year": 2026, "rate": 1, "comment": None}
    cs = ChangeSet(restores=[("3", 3, vals)])
    stmts = build_statements(FX, cs, "me@x.com", NOW, import_batch="b1")
    assert stmts[1].params == ("b1",) and "app.import_batch" in stmts[1].sql
    assert '"is_deleted" = false' in stmts[2].sql and stmts[2].params[-1] == 3
    assert len(build_statements(FX, cs, "me@x.com", NOW)) == 2
