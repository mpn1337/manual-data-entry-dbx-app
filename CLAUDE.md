# CLAUDE.md

## Databricks

- Apps work (Dash structure, auth, Lakebase, bundles, `app.yaml`): look it up in the [Apps Cookbook](https://apps-cookbook.dev/) first ([Dash recipes](https://apps-cookbook.dev/docs/category/dash)); confirm gaps in official Databricks docs.
- Workspace: https://dbc-e3f191cd-7308.cloud.databricks.com/. Always pass `--profile "free edition"`.

## Old vs. new solution

The old, abandoned solution is app `manual-data-entry-app` and Lakebase projects `manual-data-entry`, `mdm-lakebase`, `dp-interface-dev`. Leave them untouched. All work targets **v2**, and every new Databricks resource carries the `v2` suffix: app, Lakebase project and bundle are all `manual-data-entry-v2`.

## After every change

Any change (code, config, `tables/*.yaml`, `app.yaml`, `databricks.yml`) ends with a deploy, a rerun and a running-check, against the v2 app only. Run `uv run ruff check src tests` and `uv run pytest` first.

```powershell
databricks bundle deploy -t dev --profile "free edition"
databricks bundle run manual_data_entry_v2 -t dev --profile "free edition"
databricks apps get manual-data-entry-v2 --profile "free edition"
```

## UI changes

Any HTML/CSS/clientside JS, Dash layout, styling or component change: invoke `modern-web-guidance` first (`npx modern-web-guidance@latest install`), then write the code.

## Pointers

- `git push` or any `gh` write (issues, PRs): read `docs/agents/github-account.md` first.
- Issues: `docs/agents/issue-tracker.md`; triage labels: `docs/agents/triage-labels.md`.
- Domain language (`GLOSSARY.md`, `docs/adr/`): `docs/agents/domain.md`.
- Structure, dependency rules, conventions: `CODING_STANDARDS.md`.
