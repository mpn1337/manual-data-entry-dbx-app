# Coding standards

Practical rules for this repository. Keep them short; change them in the same PR as the code that needs it.

## Structure and responsibilities

```
src/mde/
  app.py          Composition root only: build Dash app, wire layout + callbacks, run server
  config.py       Managed Table config (tables/*.yaml) parsed into models
  ddl.py          DDL planning (pure)           migrate.py   migrate CLI
  edits.py        diff / validate / build SQL for a Save (pure)
  importing.py    parse an Excel file into an Import Preview; build template/export workbooks (pure)
  grid.py         Grid column defs, SELECT SQL, access/role helpers (pure)
  state.py        UI state rules as pure functions (toolbar, lock, save state)
  history.py      Change History SQL + formatting
  repository.py   Reads and writes of Managed Table data (psycopg)
  infra/          Databricks + Lakebase integrations (SCIM groups, connections)
  ui/layout.py    Page layout and components (no data access)
  ui/callbacks.py register_callbacks(app, tables): Dash callbacks, thin glue
  ui/session.py   Forwarded user identity, per-request table access
  assets/         app.css, clientside.js (auto-served by Dash)
tables/           Managed Table declarations
tests/
```

## Dependency rules

Direction: `app -> ui -> repository -> infra`; pure modules (`config`, `ddl`, `edits`, `importing`, `grid`, `state`, `history`) depend on nothing above them.

- Pure modules must not import `dash`, `flask`, `psycopg`, `databricks`, `mde.ui`, `mde.infra`, `mde.repository`.
- `repository` and `infra` must not import `dash`/`flask`/`mde.ui`. Only `infra` imports `databricks`.
- `app.py` contains no layout, callbacks, SQL or CSS.

These are enforced by `tests/test_architecture.py`.

## Where code goes

| Change | Place |
|---|---|
| Business/validation rule, SQL building | pure module (`edits`, `grid`, `state`, `ddl`) |
| New query or write | `repository.py` |
| Talking to Databricks/Lakebase APIs | `infra/` |
| New component or markup | `ui/layout.py` |
| Callback | `ui/callbacks.py` (delegate decisions to pure functions) |
| Styling | `assets/app.css` |
| Browser JS | `assets/clientside.js`, wired with `ClientsideFunction("mde", ...)` |
| New Managed Table | `tables/*.yaml` |

## UI changes: modern-web-guidance (mandatory)

Any change to what the user sees or how it behaves in the browser must start with the `modern-web-guidance` skill (install once: `npx modern-web-guidance@latest install`). Invoke it **before writing the code** and follow its guidance. Web APIs evolve quickly, so do not rely on memory.

This applies to: `ui/layout.py`, `ui/callbacks.py` output that changes markup, `assets/app.css`, `assets/clientside.js`, and grid options/column styling.

## Dash conventions

- Never embed CSS/JS in Python or patch `index_string`; use `assets/`.
- Layouts are built by functions that take data as arguments; no global mutable state. Tables are injected (`register_callbacks(app, tables)`), not imported as globals.
- Callbacks stay thin: read inputs, call a pure function or the repository, shape outputs. Put decisions in `state`/`edits` so they are unit-tested without Dash.
- User identity comes only from `ui/session.py`; check access on every callback that touches data.
- Follow the "UI changes" section above for any HTML/CSS/JS change.

## Database and Lakebase

- All SQL runs through `repository.py` (or pure SQL builders in `edits`/`grid`/`ddl`/`history`), always as the user's Access Group role with the user's token (ADR 0002).
- Short-lived connection per request via `infra.lakebase.connect`; Save is one transaction (all or nothing).
- Quote identifiers with `ddl.q`/`qt`; pass values as parameters, never interpolate.
- Schema changes go through `tables/*.yaml` + `migrate`; `migrate` applies Additive and Destructive Changes, and refuses only changes that cannot be applied safely (ADR 0003).

## Python

- Python 3.13, `uv` only. Type hints on public functions, docstrings only where intent is non-obvious.
- Ruff (`uv run ruff check src tests`) must pass; line length 120.
- Use `GLOSSARY.md` terms (Managed Table, Save, Change History...) in names and messages.
- No abstractions without two real users; no layers that only pass calls through.

## Testing

- `uv run pytest`; pure modules are tested directly, no mocks of Dash or the database.
- Live Lakebase tests are gated on `PGHOST` + `MDE_LIVE_TESTS=1`.
- A bug fix or new rule adds a test at the pure module that owns it.

## New features / changes

1. For UI changes, invoke `modern-web-guidance` first (see "UI changes").
2. Express the rule in a pure module with a test.
3. Add data access in `repository.py` if needed.
4. Add markup in `ui/layout.py`, styles in `assets/app.css`, glue in `ui/callbacks.py`.
5. Update `GLOSSARY.md` for new domain terms; add an ADR for load-bearing decisions.
6. Run ruff + pytest, then deploy per `CLAUDE.md` (v2 resources only).

## Review

- Behaviour changes update the docs that describe it (`CODING_STANDARDS.md`, ADRs, `GLOSSARY.md`) in the same diff.
- Private (underscore) names stay in their module; ruff `PLC2701` enforces it, so expose a public name instead.

## Anti-patterns

- Business logic in callbacks or `app.py`; SQL outside the repository/builders.
- Inline styles/CSS strings, JS in Python strings.
- Importing `databricks.sdk` or `psycopg.connect` outside `infra`.
- Module-level globals holding per-user state; reading the token anywhere but `ui/session.py`.
- Wrappers/factories/base classes with a single use.
