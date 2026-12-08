from datetime import UTC, datetime

from mde.history import HISTORY_SQL, history_lines

AT = datetime(2026, 1, 2, 3, 4, tzinfo=UTC)


def entry(op, old, new, by="alice@x.com"):
    return {"operation": op, "changed_by": by, "changed_at": AT, "old_values": old, "new_values": new}


def test_insert_lists_every_non_null_new_value():
    lines = history_lines([entry("INSERT", None, {"id": 1, "code": "EUR", "descr": None, "recorded_at": "t"})])
    assert [(line["operation"], line["column"], line["old"], line["new"]) for line in lines] == [
        ("Insert", "code", "", "EUR")
    ]


def test_update_lists_only_changed_columns_with_who_and_when():
    lines = history_lines([entry("UPDATE", {"code": "EUR", "descr": "a"}, {"code": "EUR", "descr": "b"})])
    assert lines == [
        {
            "changed_at": "2026-01-02 03:04",
            "event": 0,
            "changed_by": "alice@x.com",
            "operation": "Update",
            "column": "descr",
            "old": "a",
            "new": "b",
        }
    ]


def test_soft_delete_is_labelled_and_restore_too():
    gone = history_lines([entry("UPDATE", {"is_deleted": False}, {"is_deleted": True})])
    back = history_lines([entry("UPDATE", {"is_deleted": True}, {"is_deleted": False})])
    assert gone[0]["operation"] == "Soft Delete"
    assert back[0]["operation"] == "Restore"


def test_database_role_fallback_is_shown_as_recorded():
    lines = history_lines([entry("UPDATE", {"x": 1}, {"x": 2}, by="finance_edit")])
    assert lines[0]["changed_by"] == "finance_edit"


def test_query_is_scoped_to_table_and_row_newest_first():
    assert "table_name = %s AND row_id = %s" in HISTORY_SQL
    assert "ORDER BY changed_at DESC, id DESC" in HISTORY_SQL
