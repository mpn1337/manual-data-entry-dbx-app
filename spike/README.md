# Spike: on-behalf-of-user Lakebase connection (issue #1)

Throwaway code. Answers: can the app connect to Lakebase as a Postgres **group role** using the
signed-in user's own token, so the database enforces access (ADR 0002)?

Items marked **UNVERIFIED** were not confirmed in the official docs and are exactly what the spike must settle.

## Steps (you, in the workspace)

1. **Create a Lakebase Autoscaling project** (provisioned instances can no longer be created) and note the endpoint.
2. **Pick two workspace users**: one member of a Databricks group `<group>` and one non-member.
3. **Run `setup.sql`** as the project owner on a *direct* (non-`-pooler`) connection, after replacing `<group_name>`
   with the exact group name. Confirm the group-role type literal (**UNVERIFIED**: `'GROUP'`).
4. **Create the app** (`databricks apps create ...` or the UI) from this folder; set `SPIKE_GROUP_ROLE` in `app.yaml`.
   - Add the Lakebase database as an app **resource** (injects `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGSSLMODE`).
   - Enable **user authorization** with scope `postgres` (plus the default `iam.*` scopes) in the app's settings.
     **UNVERIFIED**: whether this is expressible in a bundle (`user_api_scopes`); the UI is the safe route.
5. **Deploy** (`databricks apps deploy <app> --source-code-path <workspace path to spike/>`) and start the app.
6. **Probe**, signed in as each user, by opening `<app-url>/probe`:

| Check | Expected |
|---|---|
| Member, `?mode=forwarded` | `connected: true`, `current_user` = group role, `trigger_changed_by` = member's email |
| Member, `?mode=exchange` | same (only needed if `forwarded` is rejected) |
| Non-member | connection rejected |
| Response `python` | note the runtime version; can `uv`/`app.yaml` run 3.13? (**UNVERIFIED**) |

7. **Record the findings** in `docs/adr/0002-on-behalf-of-user-group-roles-for-lakebase.md`
   (confirm, or switch to the fallback: service principal + app-enforced Access Groups) and tick the
   acceptance criteria in issue #1.

## Local sanity check (no workspace)

Not possible for the Lakebase parts; `python spike/app.py` only starts the page (`/probe` returns 400 without the forwarded token).
