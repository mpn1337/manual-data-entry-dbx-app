# Treat the configuration as the source of truth for schema, gated by CI

The `tables/*.yaml` configuration is the source of truth for Managed Tables. Removing a table or column from it is the instruction to drop it. Every difference between the configuration and the database is a **Schema Change**, graded as an **Additive Change** (structure only) or a **Destructive Change** (affects stored data). `migrate` runs automatically when the app starts and applies every Schema Change it can apply safely. The app fails to start if `migrate` refuses.

## Rules

- **Additive:** new table, new nullable column, new NOT NULL column with an explicit default, lossless type widening, dropping NOT NULL, rename with `renamed_from:`.
- **Destructive:** dropping a table, dropping a column, lossy type change (only when every existing row converts), rename without `renamed_from:` (drop plus add).
- **Refused, never applied:** NOT NULL column without a default, setting NOT NULL on a column with NULLs and no default, a lossy type change existing rows cannot satisfy, dropping a table that other tables look up.
- Change History rows for dropped tables and columns are kept.

## CI gate

A GitHub Actions workflow runs on every pull request. It compares the old and new configuration (no database, no secrets), posts or updates a single plan comment listing each Schema Change, fails on refused changes, and fails on a Destructive Change unless the PR carries the `destructive-change` label. The gate is advisory until branch protection requires it.

## Considered options

- **Explicit drop markers in the YAML** (for example `drop: true`). Rejected: the configuration would no longer describe the desired schema, retired entries would linger, and the marker would still need removing afterwards. Removal from the configuration, reviewed in a PR, is the single instruction.
- **Refuse all destructive changes in `migrate`.** Rejected: schema owners could not evolve a table at all and had to change the database by hand.
- **Manual `migrate` runs.** Rejected: the deployed configuration and database could drift apart.

## Consequences

- `migrate` must run as the service principal that owns the schema, so it can alter every table. The `data_entry` schema was recreated under it.
- Until deploys move into CI, the merge gate is advisory: a manual bundle deploy applies whatever is in the configuration, including Destructive Changes.
- CI-driven deploys, a CI service principal and a live dry-run against Lakebase for drift detection are deferred.
