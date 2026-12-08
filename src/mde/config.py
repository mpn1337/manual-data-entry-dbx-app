"""Table configuration: one YAML file per Managed Table, validated with Pydantic."""

import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

RESERVED_COLUMNS = {"id", "is_deleted", "recorded_at", "recorded_by"}
SQL_TYPES = {
    "text": "text",
    "integer": "integer",
    "bigint": "bigint",
    "numeric": "numeric",
    "boolean": "boolean",
    "date": "date",
    "timestamp": "timestamptz",
}
IDENTIFIER = re.compile(r"[a-z_][a-z0-9_]{0,62}")
GROUP_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_ .@-]{0,49}")  # no quotes or $: names are embedded in SQL
MAX_NAME = 63  # Postgres identifier limit


class ConfigError(ValueError):
    pass


class Access(BaseModel):
    model_config = ConfigDict(extra="forbid")
    read: list[str] = []
    edit: list[str] = Field(min_length=1)

    @field_validator("read", "edit")
    @classmethod
    def _groups(cls, v: list[str]) -> list[str]:
        for g in v:
            if not GROUP_NAME.fullmatch(g):
                raise ValueError(f"invalid access group name {g!r} (letters, digits, space, _ . @ -; max 50)")
        return v


class Column(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    type: Literal["text", "integer", "bigint", "numeric", "boolean", "date", "timestamp"]
    nullable: bool = True
    # Database- and application-managed columns (id, is_deleted, recorded_*) are added automatically.
    ownership: Literal["user"] = "user"
    min: float | None = None
    max: float | None = None
    regex: str | None = None
    allowed_values: list[Any] | None = None
    lookup: str | None = None
    # Required to add a NOT NULL column to an existing table; backfills existing rows.
    default: str | int | float | bool | None = None
    # Previous column name; renames the column in place so its data is kept.
    renamed_from: str | None = None

    @field_validator("renamed_from")
    @classmethod
    def _renamed_from(cls, v: str | None) -> str | None:
        if v is not None and not IDENTIFIER.fullmatch(v):
            raise ValueError(f"invalid identifier '{v}'")
        return v

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        if not IDENTIFIER.fullmatch(v):
            raise ValueError(f"invalid identifier '{v}' (lowercase letters, digits, underscore)")
        if v in RESERVED_COLUMNS:
            raise ValueError(f"column name '{v}' is reserved")
        return v

    @field_validator("regex")
    @classmethod
    def _regex(cls, v: str | None) -> str | None:
        if v is not None:
            try:
                re.compile(v)
            except re.error as e:
                raise ValueError(f"invalid regex: {e}") from e
        return v

    @model_validator(mode="after")
    def _range(self) -> "Column":
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"column '{self.name}': min is greater than max")
        return self

    def check(self, value: Any) -> str | None:
        """Return a message if value breaks this column's validation rules."""
        if value is None:
            return None if self.nullable else f"column '{self.name}' is not nullable"
        if self.min is not None and value < self.min:
            return f"column '{self.name}': {value} is below min {self.min}"
        if self.max is not None and value > self.max:
            return f"column '{self.name}': {value} is above max {self.max}"
        if self.regex is not None and not re.search(self.regex, str(value)):
            return f"column '{self.name}': '{value}' does not match regex {self.regex}"
        if self.allowed_values is not None and value not in self.allowed_values:
            return f"column '{self.name}': '{value}' is not in allowed_values"
        return None


class Table(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    description: str | None = None
    access: Access
    columns: list[Column] = Field(min_length=1)
    business_key: list[str] = Field(min_length=1)
    seed: list[dict[str, Any]] = []
    # Previous table name; renames the table in place so its rows, history and Lookups are kept.
    renamed_from: str | None = None

    @field_validator("name", "renamed_from")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        if v is not None and not IDENTIFIER.fullmatch(v):
            raise ValueError(f"invalid table name '{v}'")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> "Table":
        names = [c.name for c in self.columns]
        if len(set(names)) != len(names):
            raise ValueError(f"table '{self.name}': duplicate column names")
        for k in self.business_key:
            if k not in names:
                raise ValueError(f"table '{self.name}': business key column '{k}' is not a column")
        by_name = self.column_map
        for k in self.business_key:
            if by_name[k].nullable:
                raise ValueError(f"table '{self.name}': business key column '{k}' must be nullable: false")
        generated = [f"trg_{self.name}_history"] + [f"fk_{self.name}_{c.name}" for c in self.columns if c.lookup]
        for g in generated:
            if len(g) > MAX_NAME:
                raise ValueError(f"table \x27{self.name}\x27: generated name \x27{g}\x27 exceeds {MAX_NAME} characters")
        for i, row in enumerate(self.seed):
            for key in row:
                if key not in by_name:
                    raise ValueError(f"table '{self.name}': seed row {i + 1} has unknown column '{key}'")
            for col in self.columns:
                problem = col.check(row.get(col.name))
                if problem:
                    raise ValueError(f"table '{self.name}': seed row {i + 1}: {problem}")
        return self

    @property
    def column_map(self) -> dict[str, Column]:
        return {c.name: c for c in self.columns}


def parse_tables(documents: list[str | dict]) -> list[Table]:
    """Validate table documents; return tables ordered so Lookup targets come first."""
    tables: list[Table] = []
    for doc in documents:
        data = yaml.safe_load(doc) if isinstance(doc, str) else doc
        try:
            tables.append(Table.model_validate(data))
        except ValidationError as e:
            label = data.get("name", "?") if isinstance(data, dict) else "?"
            msgs = "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors())
            raise ConfigError(f"invalid table config '{label}': {msgs}") from e

    by_name: dict[str, Table] = {}
    for t in tables:
        if t.name in by_name:
            raise ConfigError(f"duplicate table name '{t.name}'")
        by_name[t.name] = t

    for t in tables:
        for c in t.columns:
            if c.lookup is None:
                continue
            target = by_name.get(c.lookup)
            if target is None:
                raise ConfigError(f"table '{t.name}': lookup column '{c.name}' references unknown table '{c.lookup}'")
            if len(target.business_key) != 1:
                raise ConfigError(
                    f"table '{t.name}': lookup '{c.name}' needs a single-column business key on '{c.lookup}'"
                )
            tcol = target.column_map[target.business_key[0]]
            if tcol.type != c.type:
                raise ConfigError(f"table '{t.name}': lookup '{c.name}' type differs from '{c.lookup}.{tcol.name}'")
            allowed = {row.get(tcol.name) for row in target.seed}
            for i, row in enumerate(t.seed):
                if row.get(c.name) is not None and row[c.name] not in allowed:
                    raise ConfigError(
                        f"table '{t.name}': seed row {i + 1}: '{c.name}' value {row[c.name]!r} "
                        f"is not seeded in '{c.lookup}'"
                    )

    ordered: list[Table] = []
    done: set[str] = set()
    visiting: set[str] = set()

    def visit(t: Table) -> None:
        if t.name in done:
            return
        if t.name in visiting:
            raise ConfigError(f"circular lookup involving table '{t.name}'")
        visiting.add(t.name)
        for c in t.columns:
            if c.lookup and c.lookup != t.name:
                visit(by_name[c.lookup])
        visiting.discard(t.name)
        done.add(t.name)
        ordered.append(t)

    for t in tables:
        visit(t)
    return ordered


def load_tables(directory: Path) -> list[Table]:
    files = sorted(Path(directory).glob("*.yaml"))
    return parse_tables([f.read_text(encoding="utf-8") for f in files])
