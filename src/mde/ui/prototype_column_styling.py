"""
PROTOTYPE: Column visual distinction variants (UI).

Question: "What should database-managed columns, business keys, and user-managed columns look like?"

Three variants of column styling, switchable via `?variant=A|B|C`, injected into the grid's column definitions.

This is throwaway code to validate the design. Once a variant is chosen, fold it into grid.py,
remove this file, and move the prototype to the throwaway branch.
"""

from mde.config import Table
from mde.grid import CHANGED_RULE, ERROR_RULE, ERROR_TOOLTIP, INVALID_RULE, NUMERIC_TYPES, SYSTEM_COLUMNS, WIDTHS


def column_defs_variant_a(table: Table, variant: str, lookups: dict[str, list] | None = None, can_edit: bool = True) -> list[dict]:
    """
    Variant A: Icon badges + subtle background.
    - Business keys: light blue background with 🔑 badge in header
    - System-managed: grey background (unchanged)
    - User-managed: white background (unchanged)
    """
    if variant != "A":
        return []
    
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
            d["cellClass"] = "cell-business-key"
            d["headerClass"] = "header-business-key"
            d["headerTooltip"] = f"Business key (immutable), {c.type}{'' if c.nullable else ', required'}"
        if c.type in NUMERIC_TYPES:
            d.update(type="rightAligned", cellClass=[d["cellClass"], "num"])
        if c.type == "timestamp":
            d["valueFormatter"] = {"function": "params.value ? String(params.value).replace('T', ' ').slice(0, 19) : ''"}
        if c.lookup:
            d["cellEditor"] = "agSelectCellEditor"
            d["cellEditorParams"] = {"values": lookups.get(c.lookup, [])}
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
            d["valueFormatter"] = {"function": "params.value ? String(params.value).replace('T', ' ').slice(0, 19) : ''"}
        defs.append(d)
    return defs


def column_defs_variant_b(table: Table, variant: str, lookups: dict[str, list] | None = None, can_edit: bool = True) -> list[dict]:
    """
    Variant B: Header background color-coding.
    - Business keys: light blue header background
    - System-managed: light grey header background
    - User-managed: white header background
    """
    if variant != "B":
        return []
    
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
            d["headerClass"] = "header-business-key-v2"
            d["headerTooltip"] = f"Business key (immutable), {c.type}{'' if c.nullable else ', required'}"
        if c.type in NUMERIC_TYPES:
            d.update(type="rightAligned", cellClass=[d["cellClass"], "num"])
        if c.type == "timestamp":
            d["valueFormatter"] = {"function": "params.value ? String(params.value).replace('T', ' ').slice(0, 19) : ''"}
        if c.lookup:
            d["cellEditor"] = "agSelectCellEditor"
            d["cellEditorParams"] = {"values": lookups.get(c.lookup, [])}
        defs.append(d)
    for s in SYSTEM_COLUMNS:
        d = {
            "field": s["name"],
            "headerName": s["name"],
            "editable": s["editable"],
            "cellClass": "managed-cell",
            "hide": s.get("hidden", False),
            "headerClass": "managed-header-v2",
            "headerTooltip": f"System-managed ({s['managed_by']}), read-only",
            "minWidth": WIDTHS.get(s["type"], 140),
        }
        if s["type"] == "timestamp":
            d["valueFormatter"] = {"function": "params.value ? String(params.value).replace('T', ' ').slice(0, 19) : ''"}
        defs.append(d)
    return defs


def column_defs_variant_c(table: Table, variant: str, lookups: dict[str, list] | None = None, can_edit: bool = True) -> list[dict]:
    """
    Variant C: Border + accent lines.
    - Business keys: thick blue left border on cells
    - System-managed: subtle grey right border on cells
    - User-managed: no border
    """
    if variant != "C":
        return []
    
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
            d["cellClass"] = ["cell-editable" if editable else "cell-readonly", "cell-business-key-v3"]
            d["headerClass"] = "header-business-key-v3"
            d["headerTooltip"] = f"Business key (immutable), {c.type}{'' if c.nullable else ', required'}"
        if c.type in NUMERIC_TYPES:
            d.update(type="rightAligned", cellClass=[d["cellClass"], "num"] if isinstance(d["cellClass"], str) else [*d["cellClass"], "num"])
        if c.type == "timestamp":
            d["valueFormatter"] = {"function": "params.value ? String(params.value).replace('T', ' ').slice(0, 19) : ''"}
        if c.lookup:
            d["cellEditor"] = "agSelectCellEditor"
            d["cellEditorParams"] = {"values": lookups.get(c.lookup, [])}
        defs.append(d)
    for s in SYSTEM_COLUMNS:
        d = {
            "field": s["name"],
            "headerName": s["name"],
            "editable": s["editable"],
            "cellClass": "managed-cell-v3",
            "hide": s.get("hidden", False),
            "headerClass": "managed-header-v3",
            "headerTooltip": f"System-managed ({s['managed_by']}), read-only",
            "minWidth": WIDTHS.get(s["type"], 140),
        }
        if s["type"] == "timestamp":
            d["valueFormatter"] = {"function": "params.value ? String(params.value).replace('T', ' ').slice(0, 19) : ''"}
        defs.append(d)
    return defs
