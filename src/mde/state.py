"""Pure UI-state helpers: toolbar enablement, unsaved-change summary, changed-column computation."""

from mde.config import Table


def selection_state(n_selected: int) -> dict[str, bool]:
    return {"delete_disabled": n_selected == 0, "history_disabled": n_selected != 1}


def save_state(n_changes: int) -> dict[str, bool]:
    return {"save_disabled": n_changes == 0, "discard_disabled": n_changes == 0}


def action_bar_mode(n_selected: int) -> str:
    return "selection" if n_selected else "browse"


def table_lock_reason(name: str, active: str | None, n_changes: int) -> str | None:
    """Why `name` can't be opened right now, or None if it can."""
    if n_changes and name != active:
        return f"Locked: unsaved changes in {active}"
    return None


def unsaved_summary(n_changes: int) -> tuple[str, str]:
    """(text, className) for the unsaved-change indicator."""
    if n_changes:
        return f"{n_changes} unsaved change(s)", "save-state dirty"
    return "No unsaved changes", "save-state"


def changed_columns(table: Table, row: dict, before: dict | None) -> list[str]:
    if before is None:
        return []
    return [c.name for c in table.columns if row.get(c.name) != before.get(c.name)]
