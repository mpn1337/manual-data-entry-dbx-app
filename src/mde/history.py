"""Change History of one row, formatted for display (who, when, operation, old -> new per column)."""

HISTORY_SQL = (
    "SELECT operation, changed_by, changed_at, old_values, new_values "
    'FROM "data_entry"."change_history" WHERE table_name = %s AND row_id = %s '
    "ORDER BY changed_at DESC, id DESC"
)
SYSTEM = {"id", "recorded_at", "recorded_by"}


def _show(v) -> str:
    return "" if v is None else str(v)


def _operation(entry: dict, new: dict, old: dict) -> str:
    if entry["operation"] == "INSERT":
        return "Insert"
    if "is_deleted" in new and new.get("is_deleted") != old.get("is_deleted"):
        return "Soft Delete" if new["is_deleted"] else "Restore"
    return "Update"


def history_lines(entries: list[dict]) -> list[dict]:
    """One line per changed column, in the order given (newest entry first)."""
    lines = []
    for i, e in enumerate(entries):
        old, new = e.get("old_values") or {}, e.get("new_values") or {}
        op = _operation(e, new, old)
        when = e["changed_at"]
        when = when.strftime("%Y-%m-%d %H:%M") if hasattr(when, "strftime") else str(when)
        for col, value in new.items():
            if col in SYSTEM or old.get(col) == value:
                continue
            if op == "Insert" and (value is None or col == "is_deleted"):
                continue
            lines.append(
                {
                    "changed_at": when,
                    "event": i,
                    "changed_by": e["changed_by"],
                    "operation": op,
                    "column": col,
                    "old": _show(old.get(col)),
                    "new": _show(value),
                }
            )
    return lines
