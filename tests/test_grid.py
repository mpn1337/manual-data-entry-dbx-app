from mde.config import parse_tables
from mde.grid import accessible_tables, column_defs, role_for, select_sql

TABLES = parse_tables(
    [
        """
name: currency
access: {read: [finance_read], edit: [finance_edit]}
columns:
  - {name: currency_code, type: text, nullable: false}
  - {name: description, type: text}
business_key: [currency_code]
""",
        """
name: secret
access: {read: [], edit: [admins]}
columns:
  - {name: k, type: text, nullable: false}
business_key: [k]
""",
    ]
)
CURRENCY, SECRET = TABLES
CURRENCY_FK = parse_tables(
    [
        """
name: currency
access: {read: [], edit: [a]}
columns:
  - {name: currency_code, type: text, nullable: false}
business_key: [currency_code]
""",
        """
name: fx
access: {read: [], edit: [a]}
columns:
  - {name: currency_code, type: text, nullable: false, lookup: currency}
business_key: [currency_code]
""",
    ]
)[1]
CURRENCY_FK = parse_tables(
    [
        """
name: currency
access: {read: [], edit: [a]}
columns:
  - {name: currency_code, type: text, nullable: false}
business_key: [currency_code]
""",
        """
name: fx
access: {read: [], edit: [a]}
columns:
  - {name: currency_code, type: text, nullable: false, lookup: currency}
business_key: [currency_code]
""",
    ]
)[1]


def test_tables_without_access_group_are_not_listed():
    assert [t.name for t in accessible_tables(TABLES, ["finance_read"])] == ["currency"]
    assert accessible_tables(TABLES, ["someone_else"]) == []


def test_edit_group_also_grants_access():
    assert [t.name for t in accessible_tables(TABLES, ["admins", "finance_edit"])] == ["currency", "secret"]


def test_role_for_picks_a_group_the_user_belongs_to_or_none():
    assert role_for(CURRENCY, ["x", "finance_edit"]) == "finance_edit"
    assert role_for(CURRENCY, ["admins"]) is None


def test_surrogate_key_is_hidden_and_managed_columns_are_greyed():
    cols = {c["field"]: c for c in column_defs(CURRENCY)}
    assert list(cols) == ["currency_code", "description", "is_deleted", "recorded_at", "recorded_by"]
    assert cols["description"]["cellClass"] == "cell-editable"
    assert cols["is_deleted"]["hide"] is True
    for managed in ("is_deleted", "recorded_at", "recorded_by"):
        assert cols[managed]["cellClass"] == "managed-cell"
    assert all(cols[m]["editable"] is False for m in ("is_deleted", "recorded_at", "recorded_by"))


def test_user_columns_are_editable_but_business_key_only_on_unsaved_rows():
    cols = {c["field"]: c for c in column_defs(CURRENCY)}
    assert cols["description"]["editable"] == {"function": "!params.data.is_deleted"}
    assert cols["currency_code"]["editable"] == {"function": "!!params.data._new && !params.data.is_deleted"}
    assert all(c["editable"] is False for c in column_defs(CURRENCY, can_edit=False))


def test_no_column_adds_its_own_selection_checkbox_since_the_grid_provides_one():
    defs = column_defs(CURRENCY)
    assert not any("checkboxSelection" in d or "headerCheckboxSelection" in d for d in defs)


def test_lookup_columns_use_a_dropdown_of_the_given_values():
    cols = {c["field"]: c for c in column_defs(CURRENCY_FK, {"currency": ["EUR", "USD"]})}
    assert cols["currency_code"]["cellEditor"] == "agSelectCellEditor"
    assert cols["currency_code"]["cellEditorParams"] == {"values": ["EUR", "USD"]}


def test_lookup_headers_are_tagged_and_tooltip_names_the_target():
    tables = parse_tables(
        [
            "name: currency\naccess: {read: [], edit: [a]}\n"
            "columns:\n  - {name: currency_code, type: text, nullable: false}\nbusiness_key: [currency_code]\n",
            "name: fx\naccess: {read: [], edit: [a]}\n"
            "columns:\n  - {name: currency_code, type: text, nullable: false, lookup: currency}\n"
            "business_key: [currency_code]\n",
        ]
    )
    cols = {c["field"]: c for c in column_defs(tables[1], tables={t.name: t for t in tables})}
    d = cols["currency_code"]
    assert d["headerClass"] == ["header-business-key", "header-tag-bk", "header-tag-fk"]
    assert d["headerTooltip"].startswith("Business key (immutable) · Lookup → currency.currency_code")


def test_select_sql_hides_soft_deleted_rows_unless_asked():
    assert 'FROM "data_entry"."currency"' in select_sql(CURRENCY, show_deleted=True)
    assert "WHERE NOT is_deleted" in select_sql(CURRENCY, show_deleted=False)
    assert "WHERE" not in select_sql(CURRENCY, show_deleted=True)
    assert select_sql(CURRENCY, show_deleted=True).split(" FROM ")[0] == (
        'SELECT "id", "currency_code", "description", "is_deleted", "recorded_at", "recorded_by"'
    )


def test_required_columns_flag_invalid_new_rows_and_all_user_columns_flag_changes():
    cols = {c["field"]: c for c in column_defs(CURRENCY)}
    assert set(cols["currency_code"]["cellClassRules"]) == {"cell-changed", "cell-error", "cell-invalid"}
    assert set(cols["description"]["cellClassRules"]) == {"cell-changed", "cell-error"}
    assert cols["recorded_by"].get("cellClassRules") is None


def test_role_for_prefers_edit_group_over_read_group():
    assert role_for(CURRENCY, ["finance_read", "finance_edit"]) == "finance_edit"


def test_cells_with_a_save_error_get_a_highlight_class_and_tooltip():
    defs = {d["field"]: d for d in column_defs(CURRENCY)}
    d = defs["description"]
    assert "cell-error" in d["cellClassRules"]
    assert "_errors" in d["cellClassRules"]["cell-error"]
    assert "_errors" in d["tooltipValueGetter"]["function"]
