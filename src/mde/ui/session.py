"""Per-request user identity forwarded by Databricks Apps, and what that user may access."""

from flask import request

from mde.config import Table
from mde.grid import accessible_tables, role_for
from mde.infra.databricks import user_groups


def identity() -> tuple[str | None, str | None]:
    """(access token, email) from the forwarded headers."""
    return request.headers.get("x-forwarded-access-token"), request.headers.get("x-forwarded-email")


def visible_tables(tables: dict[str, Table], token: str) -> list[Table]:
    return accessible_tables(list(tables.values()), user_groups(token))


def table_context(tables: dict[str, Table], name: str | None):
    """(token, email, table, role) for the request, or None if the user can't use the table."""
    token, email = identity()
    table = tables.get(name)
    if not token or table is None:
        return None
    role = role_for(table, user_groups(token))
    return None if role is None else (token, email or "", table, role)
