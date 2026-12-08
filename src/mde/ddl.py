"""Generate idempotent DDL for Managed Tables; refuse changes that cannot be applied safely."""

import re
from collections.abc import Iterable
from typing import Protocol

from mde.config import SQL_TYPES, Table

SCHEMA = "data_entry"
# information_schema.columns.data_type spelling for each configured SQL type
INFO_TYPES = {"timestamptz": "timestamp with time zone"}

ExistingSchema = dict[str, dict[str, tuple[str, bool]]]  # table -> column -> (data_type, nullable)


class DestructiveChangeError(Exception):
    pass


def q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def lit(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def qt(table: str) -> str:
    return f"{q(SCHEMA)}.{q(table)}"


def _default_literal(c) -> str:
    v = c.default
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return lit(v)


def _default(c) -> str:
    return "" if c.default is None else f" DEFAULT {_default_literal(c)}"


def _col_def(c) -> str:
    return f"{q(c.name)} {SQL_TYPES[c.type]}" + _default(c) + ("" if c.nullable else " NOT NULL")


def _varchar_len(db_type: str) -> int | None:
    m = re.fullmatch(r"(?:character varying|varchar)\((\d+)\)", db_type)
    return int(m.group(1)) if m else None


def is_widening(db_type: str, sql_type: str) -> bool:
    """Lossless type change: anything to text, int to bigint, varchar(n) to a larger varchar."""
    if sql_type == "text":
        return True
    if (db_type, sql_type) == ("integer", "bigint"):
        return True
    old, new = _varchar_len(db_type), _varchar_len(sql_type)
    return old is not None and new is not None and new > old


def _create_table(t: Table) -> str:
    lines = [
        f"{q('id')} bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY",
        *(_col_def(c) for c in t.columns),
        f"{q('is_deleted')} boolean NOT NULL DEFAULT false",
        f"{q('recorded_at')} timestamptz NOT NULL DEFAULT now()",
        f"{q('recorded_by')} text NOT NULL DEFAULT current_user",
        "UNIQUE (" + ", ".join(q(k) for k in t.business_key) + ")",
    ]
    return f"CREATE TABLE {qt(t.name)} (\n  " + ",\n  ".join(lines) + "\n)"


def _foreign_keys(t: Table, tables: dict[str, Table]) -> list[str]:
    out = []
    for c in t.columns:
        if c.lookup:
            target = tables[c.lookup]
            out.append(
                f"ALTER TABLE {qt(t.name)} ADD CONSTRAINT {q(f'fk_{t.name}_{c.name}')} "
                f"FOREIGN KEY ({q(c.name)}) REFERENCES {qt(c.lookup)} ({q(target.business_key[0])})"
            )
    return out


class DataProbe(Protocol):
    """Questions about stored rows that decide whether a Destructive Change is safe."""

    def converts(self, table: str, column: str, sql_type: str) -> bool:
        """Report whether every existing value of the column is valid for sql_type."""
        ...

    def has_nulls(self, table: str, column: str) -> bool: ...


class _NoData:
    """Without a database every stored-data question is answered conservatively."""

    def converts(self, table: str, column: str, sql_type: str) -> bool:
        return False

    def has_nulls(self, table: str, column: str) -> bool:
        return True


def _check_existing(t: Table, existing: dict[str, tuple[str, bool]], data: DataProbe) -> list[str]:
    wanted = {c.name: c for c in t.columns}
    system = {"id", "is_deleted", "recorded_at", "recorded_by"}
    stmts = []
    existing = dict(existing)
    for c in t.columns:  # renamed_from keeps the data; without it a rename is drop plus add
        if c.name not in existing and c.renamed_from in existing:
            stmts.append(f"ALTER TABLE {qt(t.name)} RENAME COLUMN {q(c.renamed_from)} TO {q(c.name)}")
            existing[c.name] = existing.pop(c.renamed_from)
    stmts += [
        f"ALTER TABLE {qt(t.name)} DROP COLUMN {q(name)}"
        for name in existing
        if name not in wanted and name not in system
    ]
    for name, c in wanted.items():
        if name not in existing:
            if not c.nullable and c.default is None:
                raise DestructiveChangeError(
                    f"table '{t.name}': cannot add not-null column '{name}' to an existing table "
                    "without an explicit default"
                )
            stmts.append(f"ALTER TABLE {qt(t.name)} ADD COLUMN {_col_def(c)}")
            continue
        sql_type = SQL_TYPES[c.type]
        db_type, db_nullable = existing[name]
        if db_type != INFO_TYPES.get(sql_type, sql_type):
            if not is_widening(db_type, sql_type) and not data.converts(t.name, name, sql_type):
                raise DestructiveChangeError(
                    f"table '{t.name}': cannot change type of '{name}' from {db_type} to {sql_type}: "
                    "existing rows do not all convert"
                )
            stmts.append(f"ALTER TABLE {qt(t.name)} ALTER COLUMN {q(name)} TYPE {sql_type} USING {q(name)}::{sql_type}")
        if db_nullable and not c.nullable:
            if c.default is not None:
                stmts.append(
                    f"UPDATE {qt(t.name)} SET {q(name)} = {_default_literal(c)} WHERE {q(name)} IS NULL"
                )
            elif data.has_nulls(t.name, name):
                raise DestructiveChangeError(
                    f"table '{t.name}': cannot make '{name}' not-null: existing rows contain NULLs "
                    "and no default is set"
                )
            stmts.append(f"ALTER TABLE {qt(t.name)} ALTER COLUMN {q(name)} SET NOT NULL")
        if not db_nullable and c.nullable:
            stmts.append(f"ALTER TABLE {qt(t.name)} ALTER COLUMN {q(name)} DROP NOT NULL")
    return stmts


TRIGGER_FUNCTION = f"""CREATE OR REPLACE FUNCTION {q(SCHEMA)}.record_change() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = {SCHEMA}, pg_temp AS $fn$
BEGIN
  IF TG_OP = 'INSERT' THEN
    INSERT INTO {q(SCHEMA)}.change_history     (table_name, row_id, operation, changed_by, new_values, import_batch_id)
        VALUES (TG_TABLE_NAME, NEW.id, TG_OP, coalesce(current_setting('app.user', true), current_user), to_jsonb(NEW), nullif(current_setting('app.import_batch', true), ''));
    RETURN NEW;
  ELSIF TG_OP = 'UPDATE' THEN
    INSERT INTO {q(SCHEMA)}.change_history     (table_name, row_id, operation, changed_by, old_values, new_values, import_batch_id)
        VALUES (TG_TABLE_NAME, NEW.id, TG_OP, coalesce(current_setting('app.user', true), current_user), to_jsonb(OLD), to_jsonb(NEW), nullif(current_setting('app.import_batch', true), ''));
    RETURN NEW;
  END IF;
  RETURN NULL;
END
$fn$"""

CHANGE_HISTORY = f"""CREATE TABLE IF NOT EXISTS {qt("change_history")} (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  table_name text NOT NULL,
  row_id bigint NOT NULL,
  operation text NOT NULL,
  changed_at timestamptz NOT NULL DEFAULT now(),
  changed_by text NOT NULL,
  old_values jsonb,
  new_values jsonb
)"""
# evolves a change_history created before Imports existed
CHANGE_HISTORY_IMPORT_BATCH = f"ALTER TABLE {qt('change_history')} ADD COLUMN IF NOT EXISTS import_batch_id text"


def _role(group: str) -> str:
    return (
        f"DO $mde_role$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = {lit(group)}) THEN "
        f"PERFORM databricks_create_role({lit(group)}, 'GROUP'); END IF; END $mde_role$"
    )


def _table_renames(tables: list[Table], existing: ExistingSchema) -> dict[str, Table]:
    """Old table name -> configured table, for tables renamed with renamed_from."""
    return {
        t.renamed_from: t for t in tables if t.renamed_from and t.name not in existing and t.renamed_from in existing
    }


def _rename_table(old: str, t: Table, existing: dict[str, tuple[str, bool]]) -> list[str]:
    """Rename in place, moving the history trigger, Lookup constraints and Change History with it."""
    trigger = q("trg_" + old + "_history")
    stmts = [
        f"ALTER TABLE {qt(old)} RENAME TO {q(t.name)}",
        f"DROP TRIGGER IF EXISTS {trigger} ON {qt(t.name)}",
        f"UPDATE {qt('change_history')} SET table_name = {lit(t.name)} WHERE table_name = {lit(old)}",
    ]
    for c in t.columns:
        source = c.name if c.name in existing else c.renamed_from
        if c.lookup and source in existing:
            old_fk, new_fk = f"fk_{old}_{source}", f"fk_{t.name}_{c.name}"
            stmts.append(
                f"DO $mde_fk$ BEGIN IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = {lit(old_fk)}) "
                f"THEN ALTER TABLE {qt(t.name)} RENAME CONSTRAINT {q(old_fk)} TO {q(new_fk)}; END IF; END $mde_fk$"
            )
    return stmts


def _dropped_tables(
    tables: list[Table], existing: ExistingSchema, lookups: Iterable[tuple[str, str, str]]
) -> list[str]:
    by_name = {t.name: t for t in tables}
    renamed = _table_renames(tables, existing)
    dropped = sorted(n for n in existing if n not in by_name and n not in renamed and n != "change_history")
    for table, column, target in lookups:  # (table, column, looked-up table) foreign keys in the database
        if target not in dropped or table in dropped:
            continue
        current = by_name.get(table) or renamed.get(table)
        survives = current is not None and any(column in (c.name, c.renamed_from) for c in current.columns)
        if survives:
            raise DestructiveChangeError(
                f"table '{target}': cannot drop, '{table}.{column}' looks it up; remove the lookup first"
            )
    return dropped


def plan(
    tables: list[Table],
    existing: ExistingSchema,
    data: DataProbe | None = None,
    lookups: Iterable[tuple[str, str, str]] = (),
) -> list[str]:
    """Statements to bring the database in line with the config (tables ordered lookup-targets first).

    Tables and columns missing from the config are dropped; Change History is kept. `data` answers questions about
    stored rows for lossy type changes and NOT NULL; without it those changes are refused.
    """
    data = data or _NoData()
    by_name = {t.name: t for t in tables}
    dropped = _dropped_tables(tables, existing, lookups)
    for table in tables:
        for c in table.columns:
            if c.lookup in dropped:
                raise DestructiveChangeError(f"table '{c.lookup}': cannot drop, '{table.name}.{c.name}' looks it up")

    stmts = [f"CREATE SCHEMA IF NOT EXISTS {q(SCHEMA)}"]
    groups = sorted({g for t in tables for g in (*t.access.read, *t.access.edit)})
    stmts += [_role(g) for g in groups]
    stmts += [CHANGE_HISTORY, CHANGE_HISTORY_IMPORT_BATCH]
    stmts += [f"ALTER TABLE {qt('change_history')} ENABLE ROW LEVEL SECURITY", TRIGGER_FUNCTION]
    stmts += [f"DROP TABLE IF EXISTS {qt(name)} CASCADE" for name in dropped]

    renamed = _table_renames(tables, existing)
    for old, t in renamed.items():
        stmts += _rename_table(old, t, existing[old])
    from_old = {t.name: old for old, t in renamed.items()}

    for t in tables:
        if t.name in from_old:
            stmts += _check_existing(t, existing[from_old[t.name]], data)
        elif t.name in existing:
            stmts += _check_existing(t, existing[t.name], data)
        else:
            stmts.append(_create_table(t))
            stmts += _foreign_keys(t, by_name)
        stmts.append(
            f"CREATE OR REPLACE TRIGGER {q('trg_' + t.name + '_history')} "
            f"AFTER INSERT OR UPDATE ON {qt(t.name)} FOR EACH ROW EXECUTE FUNCTION {q(SCHEMA)}.record_change()"
        )

    for g in groups:
        stmts.append(f"GRANT USAGE ON SCHEMA {q(SCHEMA)} TO {q(g)}")
        stmts.append(f"GRANT SELECT ON {qt('change_history')} TO {q(g)}")
        names = ", ".join(lit(t.name) for t in tables if g in (*t.access.read, *t.access.edit))
        policy = q("hist_" + g)
        stmts.append(f"DROP POLICY IF EXISTS {policy} ON {qt('change_history')}")
        stmts.append(
            f"CREATE POLICY {policy} ON {qt('change_history')} FOR SELECT TO {q(g)} USING (table_name IN ({names}))"
        )
    for t in tables:
        for g in t.access.read:
            stmts.append(f"GRANT SELECT ON {qt(t.name)} TO {q(g)}")
        for g in t.access.edit:
            stmts.append(f"GRANT SELECT, INSERT, UPDATE ON {qt(t.name)} TO {q(g)}")
        for c in t.columns:  # lookup dropdowns query the target table
            if c.lookup:
                for g in (*t.access.read, *t.access.edit):
                    stmts.append(f"GRANT SELECT ON {qt(c.lookup)} TO {q(g)}")
    return stmts
