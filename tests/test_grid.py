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
    assert "cellClass" not in cols["description"]
    for managed in ("is_deleted", "recorded_at", "recorded_by"):
        assert cols[managed]["cellClass"] == "managed-cell"
    assert all(c["editable"] is False for c in cols.values())


def test_select_sql_hides_soft_deleted_rows_unless_asked():
    assert 'FROM "data_entry"."currency"' in select_sql(CURRENCY, show_deleted=True)
    assert "WHERE NOT is_deleted" in select_sql(CURRENCY, show_deleted=False)
    assert "WHERE" not in select_sql(CURRENCY, show_deleted=True)
    assert select_sql(CURRENCY, show_deleted=True).split(" FROM ")[0] == (
        'SELECT "currency_code", "description", "is_deleted", "recorded_at", "recorded_by"'
    )
