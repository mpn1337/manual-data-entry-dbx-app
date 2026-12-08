import pytest

from mde.config import parse_tables
from mde.ddl import DestructiveChangeError, _is_widening, plan

CURRENCY = """
name: currency
access: {read: [users], edit: [admins]}
columns:
  - {name: currency_code, type: text, nullable: false, ownership: user}
  - {name: description, type: text}
business_key: [currency_code]
"""
FX = """
name: fx
access: {read: [users], edit: [admins]}
columns:
  - {name: currency_code, type: text, nullable: false, lookup: currency}
  - {name: year, type: integer, nullable: false}
business_key: [currency_code, year]
"""


def sql(*docs, existing=None):
    return "\n".join(plan(parse_tables(list(docs)), existing or {}))


def existing_currency():
    return {
        "currency": {
            "id": ("bigint", False),
            "currency_code": ("text", False),
            "description": ("text", True),
            "is_deleted": ("boolean", False),
            "recorded_at": ("timestamp with time zone", False),
            "recorded_by": ("text", False),
        }
    }


def test_new_table_gets_system_columns_business_key_and_schema():
    out = sql(CURRENCY)
    assert 'CREATE SCHEMA IF NOT EXISTS "data_entry"' in out
    assert 'CREATE TABLE "data_entry"."currency"' in out
    assert '"id" bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY' in out
    assert '"is_deleted" boolean NOT NULL DEFAULT false' in out
    assert '"recorded_at" timestamptz NOT NULL DEFAULT now()' in out
    assert '"recorded_by" text NOT NULL DEFAULT current_user' in out
    assert 'UNIQUE ("currency_code")' in out


def test_lookup_becomes_foreign_key_to_target_business_key():
    out = sql(CURRENCY, FX)
    assert 'FOREIGN KEY ("currency_code") REFERENCES "data_entry"."currency" ("currency_code")' in out
    assert out.index('CREATE TABLE "data_entry"."currency"') < out.index('CREATE TABLE "data_entry"."fx"')


def test_change_history_and_trigger_use_app_user_setting():
    out = sql(CURRENCY)
    assert 'CREATE TABLE IF NOT EXISTS "data_entry"."change_history"' in out
    assert "coalesce(current_setting('app.user', true), current_user)" in out
    assert "to_jsonb(OLD)" in out and "to_jsonb(NEW)" in out
    assert 'ON "data_entry"."currency"' in out


def test_group_roles_and_grants():
    out = sql(CURRENCY)
    assert "databricks_create_role('admins', 'GROUP')" in out
    assert "databricks_create_role('users', 'GROUP')" in out
    assert 'GRANT SELECT ON "data_entry"."currency" TO "users"' in out
    assert 'GRANT SELECT, INSERT, UPDATE ON "data_entry"."currency" TO "admins"' in out
    assert 'GRANT USAGE ON SCHEMA "data_entry" TO "users"' in out


def test_up_to_date_table_needs_no_schema_change():
    out = sql(CURRENCY, existing=existing_currency())
    assert 'CREATE TABLE "data_entry"."currency"' not in out
    assert 'ALTER TABLE "data_entry"."currency"' not in out


def test_new_nullable_column_is_added():
    doc = CURRENCY.replace("business_key", "  - {name: note, type: text}\nbusiness_key")
    out = sql(doc, existing=existing_currency())
    assert 'ALTER TABLE "data_entry"."currency" ADD COLUMN "note" text' in out


def test_omitted_column_is_dropped():
    existing = existing_currency()
    existing["currency"]["legacy"] = ("text", True)
    assert 'ALTER TABLE "data_entry"."currency" DROP COLUMN "legacy"' in sql(CURRENCY, existing=existing)


class Data:
    def __init__(self, converts=True, nulls=False):
        self._converts, self._nulls = converts, nulls

    def converts(self, table, column, sql_type):
        return self._converts

    def has_nulls(self, table, column):
        return self._nulls


def run(*docs, existing, data=None, lookups=()):
    return "\n".join(plan(parse_tables(list(docs)), existing, data, lookups))


def with_column(col):
    return CURRENCY.replace("business_key", f"  - {col}\nbusiness_key")


def test_new_not_null_column_on_existing_table_is_refused():
    doc = with_column("{name: note, type: text, nullable: false}")
    with pytest.raises(DestructiveChangeError, match=r"not-null column 'note'.*explicit default"):
        sql(doc, existing=existing_currency())


def test_new_not_null_column_with_default_is_added_and_backfills():
    doc = with_column("{name: note, type: text, nullable: false, default: n/a}")
    out = sql(doc, existing=existing_currency())
    assert """ALTER TABLE "data_entry"."currency" ADD COLUMN "note" text DEFAULT 'n/a' NOT NULL""" in out
    doc = with_column("{name: rank, type: integer, nullable: false, default: 0}")
    assert 'ADD COLUMN "rank" integer DEFAULT 0 NOT NULL' in sql(doc, existing=existing_currency())


@pytest.mark.parametrize(
    "db_type, col_type",
    [("integer", "bigint"), ("integer", "text"), ("boolean", "text")],
)
def test_lossless_type_widening_is_applied(db_type, col_type):
    existing = existing_currency()
    existing["currency"]["description"] = (db_type, True)
    doc = CURRENCY.replace("{name: description, type: text}", f"{{name: description, type: {col_type}}}")
    assert f'ALTER COLUMN "description" TYPE {col_type}' in sql(doc, existing=existing)


def test_varchar_growth_is_widening_but_shrinking_is_not():
    assert _is_widening("character varying(10)", "varchar(20)")
    assert not _is_widening("character varying(20)", "varchar(10)")
    assert not _is_widening("bigint", "integer")


INT_DESCRIPTION = CURRENCY.replace("{name: description, type: text}", "{name: description, type: integer}")


def test_lossy_type_change_applies_only_when_all_rows_convert():
    existing = existing_currency()
    out = run(INT_DESCRIPTION, existing=existing, data=Data(converts=True))
    assert 'ALTER COLUMN "description" TYPE integer USING "description"::integer' in out
    with pytest.raises(DestructiveChangeError, match=r"cannot change type of 'description'.*do not all convert"):
        run(INT_DESCRIPTION, existing=existing, data=Data(converts=False))


def test_lossy_type_change_is_refused_without_data_to_check():
    with pytest.raises(DestructiveChangeError, match="change type of 'description'"):
        sql(INT_DESCRIPTION, existing=existing_currency())


NOT_NULL_DESCRIPTION = CURRENCY.replace(
    "{name: description, type: text}", "{name: description, type: text, nullable: false}"
)


def test_dropping_not_null_is_applied():
    existing = existing_currency()
    existing["currency"]["description"] = ("text", False)
    assert 'ALTER COLUMN "description" DROP NOT NULL' in sql(CURRENCY, existing=existing)


def test_making_column_not_null_needs_no_nulls_or_a_default():
    existing = existing_currency()
    out = run(NOT_NULL_DESCRIPTION, existing=existing, data=Data(nulls=False))
    assert 'ALTER COLUMN "description" SET NOT NULL' in out
    with pytest.raises(DestructiveChangeError, match=r"cannot make 'description' not-null.*NULLs"):
        run(NOT_NULL_DESCRIPTION, existing=existing, data=Data(nulls=True))
    with_default = NOT_NULL_DESCRIPTION.replace("nullable: false}", "nullable: false, default: n/a}")
    out = run(with_default, existing=existing, data=Data(nulls=True))
    assert """SET "description" = 'n/a' WHERE "description" IS NULL""" in out
    assert out.index("IS NULL") < out.index("SET NOT NULL")


def test_omitted_table_is_dropped_and_change_history_is_kept():
    existing = existing_currency()
    existing["orphan"] = {"id": ("bigint", False)}
    out = sql(CURRENCY, existing=existing)
    assert 'DROP TABLE IF EXISTS "data_entry"."orphan" CASCADE' in out
    assert 'DROP TABLE IF EXISTS "data_entry"."currency"' not in out
    assert "DROP TABLE" not in out.replace('DROP TABLE IF EXISTS "data_entry"."orphan" CASCADE', "")
    assert "change_history" in out and 'DROP TABLE IF EXISTS "data_entry"."change_history"' not in out


def test_dropping_a_table_other_tables_look_up_is_refused():
    existing = existing_currency()
    existing["fx"] = {"id": ("bigint", False), "currency_code": ("text", False), "year": ("integer", False)}
    fx_plain = FX.replace(", lookup: currency", "")
    lookups = [("fx", "currency_code", "currency")]
    with pytest.raises(DestructiveChangeError, match=r"cannot drop.*'fx.currency_code' looks it up"):
        run(fx_plain, existing=existing, lookups=lookups)


def test_dropping_a_lookup_table_together_with_its_referencing_column_is_allowed():
    existing = existing_currency()
    existing["fx"] = {"id": ("bigint", False), "currency_code": ("text", False), "year": ("integer", False)}
    fx_no_code = """
name: fx
access: {read: [users], edit: [admins]}
columns:
  - {name: year, type: integer, nullable: false}
business_key: [year]
"""
    lookups = [("fx", "currency_code", "currency")]
    out = run(fx_no_code, existing=existing, lookups=lookups)
    assert 'DROP TABLE IF EXISTS "data_entry"."currency" CASCADE' in out
    assert 'DROP COLUMN "currency_code"' in out


def test_lookup_target_is_readable_by_referencing_tables_groups():
    out = sql(CURRENCY, FX)
    assert 'GRANT SELECT ON "data_entry"."currency" TO "admins"' in out


def test_change_history_has_row_level_security_per_group():
    out = sql(CURRENCY, FX)
    assert 'ALTER TABLE "data_entry"."change_history" ENABLE ROW LEVEL SECURITY' in out
    assert "table_name IN ('currency', 'fx')" in out


def test_change_history_gets_import_batch_column_and_trigger_records_it():
    out = sql(CURRENCY, FX)
    assert "ADD COLUMN IF NOT EXISTS import_batch_id text" in out
    assert "current_setting('app.import_batch', true)" in out


def test_column_rename_with_renamed_from_keeps_data():
    existing = existing_currency()
    doc = CURRENCY.replace("{name: description, type: text}", "{name: label, type: text, renamed_from: description}")
    out = sql(doc, existing=existing)
    assert 'RENAME COLUMN "description" TO "label"' in out
    assert "DROP COLUMN" not in out and 'ADD COLUMN "label"' not in out
    assert "RENAME COLUMN" not in sql(doc, existing=_renamed(existing))


def _renamed(existing):
    cols = dict(existing["currency"])
    cols["label"] = cols.pop("description")
    return {"currency": cols}


def test_column_rename_without_renamed_from_is_drop_plus_add():
    doc = CURRENCY.replace("{name: description, type: text}", "{name: label, type: text}")
    out = sql(doc, existing=existing_currency())
    assert 'DROP COLUMN "description"' in out and 'ADD COLUMN "label" text' in out
    assert "RENAME" not in out


def test_table_rename_with_renamed_from_keeps_data_and_lookups():
    existing = existing_currency()
    existing["fx"] = {"id": ("bigint", False), "currency_code": ("text", False), "year": ("integer", False)}
    doc = CURRENCY.replace("name: currency\n", "name: money\nrenamed_from: currency\n")
    fx = FX.replace("lookup: currency", "lookup: money")
    out = sql(doc, fx, existing=existing)
    assert 'ALTER TABLE "data_entry"."currency" RENAME TO "money"' in out
    assert 'DROP TRIGGER IF EXISTS "trg_currency_history" ON "data_entry"."money"' in out
    assert "SET table_name = 'money' WHERE table_name = 'currency'" in out
    assert "DROP TABLE" not in out and 'CREATE TABLE "data_entry"' not in out
    assert "RENAME TO" not in sql(doc, fx, existing=_after_table_rename(existing))


def _after_table_rename(existing):
    return {"money": existing["currency"], "fx": existing["fx"]}


def test_table_rename_without_renamed_from_is_drop_plus_create():
    out = sql(CURRENCY.replace("name: currency\n", "name: money\n"), existing=existing_currency())
    assert 'DROP TABLE IF EXISTS "data_entry"."currency" CASCADE' in out
    assert 'CREATE TABLE "data_entry"."money"' in out and "RENAME TO" not in out
