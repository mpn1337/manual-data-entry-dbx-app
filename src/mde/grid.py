"""Read-only grid view model: which tables a user sees, and how their columns are shown."""

from mde.config import Table
from mde.ddl import q, qt

MANAGED_COLUMNS = ("is_deleted", "recorded_at", "recorded_by")


def groups_of(table: Table) -> list[str]:
    return [*table.access.read, *table.access.edit]


def role_for(table: Table, user_groups: list[str]) -> str | None:
    """Get the Access Group (Postgres role) to connect as, or None if the user has no access."""
    for g in (*table.access.edit, *table.access.read):  # prefer edit so editors who also read can save
        if g in user_groups:
            return g
    return None


def accessible_tables(tables: list[Table], user_groups: list[str]) -> list[Table]:
    return [t for t in tables if role_for(t, user_groups) is not None]


# Column metadata for system-managed columns; business columns carry managed_by="user", editable=True.
SYSTEM_COLUMNS = (
    {"name": "is_deleted", "managed_by": "application", "editable": False, "type": "boolean", "hidden": True},
    {"name": "recorded_at", "managed_by": "database", "editable": False, "type": "timestamp"},
    {"name": "recorded_by", "managed_by": "database", "editable": False, "type": "text"},
)
NUMERIC_TYPES = ("integer", "bigint", "numeric")
WIDTHS = {"integer": 100, "bigint": 120, "numeric": 120, "boolean": 100, "date": 130, "timestamp": 180}
TIMESTAMP_FORMATTER = {"function": "params.value ? String(params.value).replace('T', ' ').slice(0, 19) : ''"}

CHANGED_RULE = "!!params.data._changed && params.data._changed.includes(params.colDef.field)"
ERROR_RULE = "!!(params.data._errors && params.data._errors[params.colDef.field])"
ERROR_TOOLTIP = "params.data && params.data._errors ? params.data._errors[params.colDef.field] : null"
INVALID_RULE = '!!params.data._new && (params.value == null || params.value === "")'


def column_defs(
    table: Table, lookups: dict[str, list] | None = None, can_edit: bool = True, tables: dict[str, Table] | None = None
) -> list[dict]:
    """ag-grid column definitions. The Surrogate Key (id) is omitted; system-managed columns are read-only.

    Behaviour comes from column metadata (managed_by / editable). The Business Key is editable only on unsaved
    rows; Lookup columns get a dropdown of `lookups[target]`.
    
    Business keys and system-managed columns are visually distinguished via header background colors:
    - Business keys: blue header background
    - System-managed: grey header background
    - User-managed: white header background (default)
    """
    lookups = lookups or {}
    defs = []
    for c in table.columns:
        meta = {"managed_by": c.ownership, "editable": True}
        rule = "!params.data.is_deleted"
        is_business_key = c.name in table.business_key
        if is_business_key:
            rule = "!!params.data._new && " + rule
        editable = can_edit and meta["editable"]
        d: dict = {
            "field": c.name,
            "headerName": c.name,
            "editable": {"function": rule} if editable else False,
            "cellClass": "cell-editable" if editable else "cell-readonly",
            "cellClassRules": {
                "cell-changed": CHANGED_RULE,
                "cell-error": ERROR_RULE,
                **({} if c.nullable else {"cell-invalid": INVALID_RULE}),
            },
            "tooltipValueGetter": {"function": ERROR_TOOLTIP},
            "headerTooltip": f"{c.type}{'' if c.nullable else ', required'}",
            "minWidth": WIDTHS.get(c.type, 140),
        }
        if is_business_key:
            d["headerClass"] = ["header-business-key", "header-tag-bk"]
            d["headerTooltip"] = f"Business key (immutable), {c.type}{'' if c.nullable else ', required'}"
        if c.lookup:
            d["headerClass"] = [*d.get("headerClass", []), "header-tag-fk"]
            target = c.lookup
            if tables and c.lookup in tables:
                target = f"{c.lookup}.{tables[c.lookup].business_key[0]}"
            d["headerTooltip"] = (
                f"Lookup → {target}{' · Business key (immutable)' if is_business_key else ''}, "
                f"{c.type}{'' if c.nullable else ', required'}"
            )
        elif c.allowed_values:
            d["headerClass"] = [*d.get("headerClass", []), "header-tag-enum"]
            bk_suffix = " · Business key (immutable)" if is_business_key else ""
            d["headerTooltip"] = (
                f"Enum, {c.type}{'' if c.nullable else ', required'}{bk_suffix}"
            )
        if c.type in NUMERIC_TYPES:
            d.update(type="rightAligned", cellClass=[d["cellClass"], "num"])
        if c.type == "timestamp":
            d["valueFormatter"] = TIMESTAMP_FORMATTER
        if c.lookup:
            d["cellEditor"] = "agSelectCellEditor"
            d["cellEditorParams"] = {"values": lookups.get(c.lookup, [])}
        elif c.allowed_values:
            d["cellEditor"] = "agSelectCellEditor"
            d["cellEditorParams"] = {"values": c.allowed_values}
        defs.append(d)
    for s in SYSTEM_COLUMNS:
        d = {
            "field": s["name"],
            "headerName": s["name"],
            "editable": s["editable"],
            "cellClass": "managed-cell",
            "hide": s.get("hidden", False),
            "headerClass": "managed-header",
            "headerTooltip": f"System-managed ({s['managed_by']}), read-only",
            "minWidth": WIDTHS.get(s["type"], 140),
        }
        if s["type"] == "timestamp":
            d["valueFormatter"] = TIMESTAMP_FORMATTER
        defs.append(d)
    return defs


def select_sql(table: Table, show_deleted: bool) -> str:
    cols = ", ".join(q(d["field"]) for d in ({"field": "id"}, *column_defs(table)))

    where = "" if show_deleted else " WHERE NOT is_deleted"
    return f"SELECT {cols} FROM {qt(table.name)}{where} ORDER BY {q('id')}"
