from mde.config import parse_tables
from mde.schema_diff import classify, render_plan

BASE = """
name: currency
access: {read: [users], edit: [admins]}
columns:
  - {name: code, type: text, nullable: false}
  - {name: note, type: text}
  - {name: rank, type: integer}
business_key: [code]
"""
FX = """
name: fx
access: {read: [users], edit: [admins]}
columns:
  - {name: code, type: text, nullable: false, lookup: currency}
business_key: [code]
"""


def kinds(old, new):
    return {(c.kind, c.table, c.column) for c in classify(parse_tables(old), parse_tables(new))}


def test_identical_configs_have_no_changes():
    assert classify(parse_tables([BASE]), parse_tables([BASE])) == []
    assert render_plan([]) == "No Schema Changes."


def test_additive_changes():
    new = BASE.replace("{name: rank, type: integer}", "{name: rank, type: bigint}\n  - {name: extra, type: text}")
    new = new.replace("{name: note, type: text}", "{name: note, type: text, renamed_from: memo}")
    assert kinds([BASE], [new]) == {
        ("additive", "currency", "rank"),
        ("additive", "currency", "extra"),
    }
    assert kinds([BASE.replace("note", "memo")], [new]) >= {("additive", "currency", "note")}
    assert kinds([BASE], [BASE, FX]) == {("additive", "fx", None)}


def test_destructive_changes_named_in_plan():
    new = BASE.replace("  - {name: note, type: text}\n", "").replace("rank, type: integer", "rank, type: boolean")
    changes = classify(parse_tables([BASE, FX]), parse_tables([new]))
    assert {(c.kind, c.table, c.column) for c in changes} >= {
        ("destructive", "currency", "note"),
        ("destructive", "currency", "rank"),
        ("destructive", "fx", None),
    }
    plan = render_plan(changes)
    assert "**DESTRUCTIVE** `currency.note`" in plan
    assert "**DESTRUCTIVE** `fx`" in plan


def test_rename_without_renamed_from_is_drop_plus_add():
    new = BASE.replace("note", "memo")
    assert kinds([BASE], [new]) == {("destructive", "currency", "note"), ("additive", "currency", "memo")}


def test_refused_changes_reported_first():
    new = BASE.replace("  - {name: rank", "  - {name: req, type: text, nullable: false}\n  - {name: rank")
    changes = classify(parse_tables([BASE, FX]), parse_tables([new, FX]))
    assert ("refused", "currency", "req") in {(c.kind, c.table, c.column) for c in changes}
    assert render_plan(changes).startswith("- **REFUSED** `currency.req`")


def test_dropping_a_looked_up_table_is_refused():
    tables = parse_tables([BASE, FX])
    changes = classify(tables, [t for t in tables if t.name == "fx"])
    assert any(c.kind == "refused" and c.table == "currency" for c in changes)


def test_table_rename_keeps_data():
    new = BASE.replace("name: currency", "name: money\nrenamed_from: currency")
    assert kinds([BASE], [new]) == {("additive", "money", None)}


def test_gate_requires_label_for_destructive_and_fails_refused():
    from mde.schema_diff import SchemaChange, gate

    drop = [SchemaChange("destructive", "t", "c", "drop column 'c' and its data")]
    assert gate(drop, set())
    assert gate(drop, {"destructive-change"}) == []
    refused = [SchemaChange("refused", "t", "c", "NOT NULL column 'c' needs an explicit default")]
    assert gate(refused, {"destructive-change"})
    assert gate([], set()) == []
