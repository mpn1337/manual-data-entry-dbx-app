"""Compare two configurations: classify every Schema Change and render a plan (pure, needs no database)."""

from dataclasses import dataclass
from typing import Literal

from mde.config import SQL_TYPES, Table
from mde.ddl import _is_widening

Kind = Literal["additive", "destructive", "refused"]


@dataclass(frozen=True)
class SchemaChange:
    kind: Kind
    table: str
    column: str | None
    description: str


def _column_changes(old: Table, new: Table) -> list[SchemaChange]:
    out: list[SchemaChange] = []
    old_cols = {c.name: c for c in old.columns}
    renamed = {c.renamed_from: c for c in new.columns if c.renamed_from in old_cols and c.name not in old_cols}
    new_cols = {c.name: c for c in new.columns}

    def add(kind: Kind, column: str, text: str) -> None:
        out.append(SchemaChange(kind, new.name, column, text))

    for c in new.columns:
        previous = old_cols.get(c.name) or (old_cols[c.renamed_from] if c.renamed_from in renamed else None)
        if previous is None:
            if c.nullable:
                add("additive", c.name, f"add nullable column '{c.name}'")
            elif c.default is not None:
                add("additive", c.name, f"add NOT NULL column '{c.name}' with default {c.default!r}")
            else:
                add("refused", c.name, f"NOT NULL column '{c.name}' needs an explicit default")
            continue
        if previous.name != c.name:
            add("additive", c.name, f"rename column '{previous.name}' to '{c.name}'")
        if previous.type != c.type:
            if _is_widening(SQL_TYPES[previous.type], SQL_TYPES[c.type]):
                add("additive", c.name, f"widen '{c.name}' from {previous.type} to {c.type}")
            else:
                add("destructive", c.name, f"lossy type change of '{c.name}' from {previous.type} to {c.type}")
        if previous.nullable and not c.nullable:
            note = "" if c.default is not None else " (refused at apply time if existing rows contain NULLs)"
            add("additive", c.name, f"make '{c.name}' NOT NULL{note}")
        elif not previous.nullable and c.nullable:
            add("additive", c.name, f"drop NOT NULL from '{c.name}'")

    for name in old_cols:
        if name not in new_cols and name not in renamed:
            add("destructive", name, f"drop column '{name}' and its data")
    return out


def classify(old: list[Table], new: list[Table]) -> list[SchemaChange]:
    """Every Schema Change needed to go from the old configuration to the new one."""
    old_by = {t.name: t for t in old}
    new_by = {t.name: t for t in new}
    renames = {t.renamed_from: t for t in new if t.renamed_from in old_by and t.name not in old_by}
    changes: list[SchemaChange] = []

    for t in new:
        previous = old_by.get(t.name) or next((old_by[o] for o, n in renames.items() if n is t), None)
        if previous is None:
            changes.append(SchemaChange("additive", t.name, None, f"create table '{t.name}'"))
            continue
        if previous.name != t.name:
            changes.append(SchemaChange("additive", t.name, None, f"rename table '{previous.name}' to '{t.name}'"))
        changes += _column_changes(previous, t)

    surviving = {(t.name, c.name): c.lookup for t in new for c in t.columns if c.lookup}
    for name in old_by:
        if name in new_by or name in renames:
            continue
        changes.append(SchemaChange("destructive", name, None, f"drop table '{name}' and all its rows"))
        for (table, column), target in surviving.items():
            if target == name:
                changes.append(
                    SchemaChange("refused", name, None, f"cannot drop '{name}': '{table}.{column}' looks it up")
                )
    return changes


def render_plan(changes: list[SchemaChange]) -> str:
    """Readable Markdown plan; Destructive and refused changes are marked and named."""
    if not changes:
        return "No Schema Changes."
    marks = {"refused": "REFUSED", "destructive": "DESTRUCTIVE", "additive": "Additive"}
    lines = []
    for kind in ("refused", "destructive", "additive"):
        for ch in (c for c in changes if c.kind == kind):
            target = ch.table if ch.column is None else f"{ch.table}.{ch.column}"
            lines.append(f"- **{marks[kind]}** `{target}`: {ch.description}")
    return "\n".join(lines)


def gate(changes: list[SchemaChange], labels: set[str]) -> list[str]:
    """Reasons the PR must fail CI: refused changes, or Destructive Changes without the label."""
    problems = [f"refused: {c.description}" for c in changes if c.kind == "refused"]
    if any(c.kind == "destructive" for c in changes) and "destructive-change" not in labels:
        problems.append("Destructive Change without the 'destructive-change' label")
    return problems
