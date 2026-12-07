# manual-data-entry-v2

Dash app for editing Managed Tables stored in Lakebase (Postgres), declared in `tables/*.yaml`. Python 3.13, `uv` only.

## Run

Needs Databricks Apps forwarded-token headers, so it is meant to run deployed. Locally:

```powershell
uv sync
$env:PGHOST="..."; $env:PGDATABASE="databricks_postgres"; $env:DATABRICKS_HOST="https://..."
uv run python -m mde.app
```

## Migrate

Run as the database owner / service principal (`PG*` env vars set):

```powershell
uv run migrate --dry-run
uv run migrate
```

migrate only applies safe changes (new tables, new nullable columns), refuses destructive diffs, and seeds only empty tables.

## Test

```powershell
uv run pytest    # live tests skipped unless PGHOST + MDE_LIVE_TESTS=1
```

## Deploy

```powershell
databricks bundle validate
databricks bundle deploy
databricks bundle run manual_data_entry_v2
```

The app acts on behalf of the signed-in user (scope `postgres`); users reach tables through their Access Group roles (ADR 0002).

## Change History

Select one row and press **History** to see who/when/operation and old -> new per column, from `change_history` (inserts, updates and Soft Deletes; `changed_by` falls back to the Postgres role for changes made outside the app).
