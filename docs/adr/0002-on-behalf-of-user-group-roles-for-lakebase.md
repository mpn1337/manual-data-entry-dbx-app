# Connect to Lakebase as Postgres group roles using the user's own token

The database, not the app, enforces access to Managed Tables. Each Access Group declared in a table's YAML becomes a Postgres group role, and the `migrate` step applies GRANTs to those roles. For each request, the app connects to Lakebase as the group role that grants the access needed. It uses the signed-in user's forwarded OAuth token (Databricks Apps on-behalf-of-user, `postgres` scope) as the password. The app's service principal owns the schema and runs `migrate` and seeding only.

## Considered options

- **Service principal for all access, with Access Groups checked in the app.** Simpler: one connection pool, and the documented path for Databricks Apps. We rejected it because the user's own credentials should be what grants access to data.
- **One Postgres role per user.** We rejected it because of the cost of creating roles and GRANTs for every user, and the limit of 500 roles per branch.

## Consequences

- No documentation shows a forwarded user token being accepted as a Postgres password. A spike must prove that before we build on it. If it fails, we fall back to the service principal option.
- Group roles can't use the PgBouncer pooler. Each request opens a direct, short-lived connection. That's acceptable for fewer than about 50 users.
- `current_user` is the group role, not the person. The app sets `app.user` to the user's email for Change History, so recording who made a change relies on the app.
- Group membership is checked at connection time. Renaming a Databricks group breaks its role, which must then be recreated.

## Spike result (issue #1, 2026-12-07)

- Confirmed on Free Edition: the forwarded user token (`x-forwarded-access-token`, bundle `user_api_scopes: [postgres]`) works directly as the Postgres password on the direct endpoint, connecting as a group role (`current_user` = group).
- `databricks_create_role('<group>', 'GROUP')` is the correct literal.
- The `SET LOCAL app.user` trigger recorded the user's email in `changed_by`.
- A user outside the group is rejected (`OAuth: User is not authorized`). Account-managed groups cannot be edited from the workspace.
- Python 3.13 works on the Apps runtime when the app has `pyproject.toml` + `uv.lock` and no `requirements.txt` (uv is then used; `requires-python` picks the version; `uv.lock` is mandatory).
- Bundle database resource needs the full `projects/.../databases/<id>` path.
- Not tested: a non-member user inside the app (single-user workspace).

