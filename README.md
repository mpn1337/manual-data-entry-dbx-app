# manual-data-entry-v2

```powershell
uv sync
uv run pytest                 # live tests skipped unless PGHOST + MDE_LIVE_TESTS=1
uv run migrate --dry-run      # needs PG* env vars (owner / service principal)
uv run migrate
```n
Tables are declared in `tables/*.yaml`. migrate only applies safe changes (new tables, new nullable columns), refuses destructive diffs, and seeds only empty tables.
