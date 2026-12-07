"""Read-only grid view model: which tables a user sees, and how their columns are shown."""

from mde.config import Table
from mde.ddl import q, qt

MANAGED_COLUMNS = ("is_deleted", "recorded_at", "recorded_by")


def groups_of(table: Table) -> list[str]:
    return [*table.access.read, *table.access.edit]


def role_for(table: Table, user_groups: list[str]) -> str | None:
    """The Access Group (Postgres role) to connect as, or None if the user has no access."""
    for g in (*table.access.edit, *table.access.read):  # prefer edit so editors who also read can save
        if g in user_groups:
            return g
    return None


def accessible_tables(tables: list[Table], user_groups: list[str]) -> list[Table]:
    return [t for t in tables if role_for(t, user_groups) is not None]


def column_defs(table: Table, lookups: dict[str, list] | None = None, can_edit: bool = True) -> list[dict]:
    """ag-grid column definitions. The Surrogate Key (id) is omitted; managed columns are greyed.

    The Business Key is editable only on unsaved rows; Lookup columns get a dropdown of `lookups[target]`.
    """
    lookups = lookups or {}
    defs = []
    for c in table.columns:
        rule = "!params.data.is_deleted"
        if c.name in table.business_key:
            rule = "!!params.data._new && " + rule
        d: dict = {"field": c.name, "headerName": c.name, "editable": {"function": rule} if can_edit else False}
        if c.lookup:
            d["cellEditor"] = "agSelectCellEditor"
            d["cellEditorParams"] = {"values": lookups.get(c.lookup, [])}
        defs.append(d)
    defs += [{"field": n, "headerName": n, "editable": False, "cellClass": "managed-cell"} for n in MANAGED_COLUMNS]
    return defs


def select_sql(table: Table, show_deleted: bool) -> str:
    cols = ", ".join(q(d["field"]) for d in ({"field": "id"}, *column_defs(table)))

    where = "" if show_deleted else " WHERE NOT is_deleted"
    return f"SELECT {cols} FROM {qt(table.name)}{where} ORDER BY {q('id')}"
