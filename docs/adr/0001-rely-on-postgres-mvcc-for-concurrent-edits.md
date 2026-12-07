# Rely on Postgres MVCC and row locking for concurrent edits

Several Data Entry Users may edit the same Managed Table at the same time. We use only PostgreSQL's built-in concurrency control (MVCC and row-level locking inside each Save transaction). We do not add a version column or any optimistic concurrency check.

## Considered options

- **Postgres MVCC only (chosen).** Simplest option: no extra columns and no conflict-handling UI.
- **Optimistic concurrency using an application-managed `row_version` column.** Each Save updates a row only if its version hasn't changed since the user loaded it, and rejects the Save as an Edit Conflict otherwise. We rejected this for now as extra complexity we haven't yet shown we need.

## Consequences

- MVCC protects only transactions that overlap in time. A user's load-edit-Save cycle spans several requests and is not one transaction. So if two users edit the same row from stale copies, **the last Save wins**, and the app does not warn anyone.
- Change History still records both writes, so an overwritten value can be found and restored.
- If lost updates become a problem, we'll add a `row_version` column and an application-managed version check. This is an additive change: a new column plus a different `WHERE` clause on updates.
