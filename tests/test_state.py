from mde.config import parse_tables
from mde.state import action_bar_mode, changed_columns, save_state, selection_state, table_lock_reason, unsaved_summary

(TABLE,) = parse_tables(
    [
        """
name: currency
access: {read: [r], edit: [e]}
columns:
  - {name: currency_code, type: text, nullable: false}
  - {name: description, type: text}
business_key: [currency_code]
"""
    ]
)


def test_selection_enables_delete_for_any_selection_and_history_for_exactly_one():
    assert selection_state(0) == {"delete_disabled": True, "history_disabled": True}
    assert selection_state(1) == {"delete_disabled": False, "history_disabled": False}
    assert selection_state(3) == {"delete_disabled": False, "history_disabled": True}


def test_save_and_discard_are_enabled_only_with_unsaved_changes():
    assert save_state(0)["save_disabled"] is True
    assert save_state(0)["discard_disabled"] is True
    assert save_state(2)["save_disabled"] is False
    assert save_state(2)["discard_disabled"] is False


def test_unsaved_summary_text_and_style():
    assert unsaved_summary(0) == ("No unsaved changes", "save-state")
    assert unsaved_summary(2) == ("2 unsaved change(s)", "save-state dirty")


def test_changed_columns_lists_user_columns_that_differ_from_the_saved_row():
    before = {"currency_code": "EUR", "description": "Euro"}
    assert changed_columns(TABLE, {"currency_code": "EUR", "description": "Euro!"}, before) == ["description"]
    assert changed_columns(TABLE, dict(before), before) == []


def test_changed_columns_is_empty_for_unsaved_rows():
    assert changed_columns(TABLE, {"currency_code": "EUR", "description": "x"}, None) == []


def test_action_bar_shows_selection_mode_only_when_rows_are_selected():
    assert action_bar_mode(0) == "browse"
    assert action_bar_mode(1) == "selection"
    assert action_bar_mode(4) == "selection"


def test_other_tables_are_locked_only_while_changes_are_unsaved():
    assert table_lock_reason("fx", "currency", 2) == "Locked: unsaved changes in currency"
    assert table_lock_reason("currency", "currency", 2) is None
    assert table_lock_reason("fx", "currency", 0) is None

