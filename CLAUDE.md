# CLAUDE.md

This file documents conventions and guidance for agents working in this repository.

## Databricks Apps research

Before building or changing anything on Databricks Apps (Dash app structure, authentication, connecting to Lakebase, bundles, `app.yaml`), always look it up in the Databricks Apps Cookbook first: https://apps-cookbook.dev/ (Dash recipes: https://apps-cookbook.dev/docs/category/dash). Use official Databricks docs to confirm anything the cookbook doesn't cover.

Databricks CLI profile for this project's workspace: `free edition` (https://dbc-e3f191cd-7308.cloud.databricks.com/). Always pass `--profile "free edition"`.

## UI changes: modern-web-guidance (RULE)

Every time something is added or changed in the UI (HTML/CSS/clientside JS, Dash layout, styling, components), first invoke the `modern-web-guidance` skill (installed via `npx modern-web-guidance@latest install`) and follow its guidance before writing the code.

## Old vs. new solution (IMPORTANT)

The workspace already contains an **old, abandoned solution**: app `manual-data-entry-app`, Lakebase project `manual-data-entry` (also `mdm-lakebase` and `dp-interface-dev`). **Never modify, deploy to, or reuse these.** All work in this repository targets the **v2** solution, and every new Databricks resource must carry the `v2` suffix: app `manual-data-entry-v2`, Lakebase project `manual-data-entry-v2`, bundle name `manual-data-entry-v2`.

## Deploy after every change (RULE)

Every time a change is introduced (code, config, `tables/*.yaml`, `app.yaml`, `databricks.yml`), deploy the bundle and rerun the app afterwards, then check that it is running:

```powershell
databricks bundle deploy -t dev --profile "free edition"
databricks bundle run manual_data_entry_v2 -t dev --profile "free edition"
databricks apps get manual-data-entry-v2 --profile "free edition"
```

Only target the v2 app; never the old solution.

## Agent skills

### Git push with mpn1337 account

**Pushing changes requires the `mpn1337` GitHub account.** The default `mathias-nissen_twoday` account is an Enterprise Managed User and gets a 403 on git push. 

Before pushing:

```powershell
# Clear the GH_TOKEN environment variable (if set)
Remove-Item Env:GH_TOKEN -ErrorAction SilentlyContinue

# Switch gh to mpn1337
gh auth switch --user mpn1337

# Verify gh is using mpn1337
gh auth status
```

**To push:** git may cache credentials incorrectly. Use this method to push reliably:

```powershell
# Get the token from gh and push directly with token auth
$token = & { $env:GH_TOKEN = ""; gh auth token }
$uri = "https://oauth2:$token@github.com/mpn1337/manual-data-entry-dbx-app.git"
git remote set-url origin $uri
git push

# Restore the standard URL afterwards
git remote set-url origin "https://github.com/mpn1337/manual-data-entry-dbx-app.git"
```

If the above fails, manually clear Windows Credential Manager cached entries for github.com before retrying:

```powershell
cmdkey /delete:git:https://github.com
cmdkey /delete:"LegacyGeneric:target=git:https://github.com/mpn1337/manual-data-entry-dbx-app.git"
```

**Switch back after pushing** (optional, but clean):

```powershell
gh auth switch --user mathias-nissen_twoday
```

### Issue tracker

Issues live in GitHub Issues. See `docs/agents/issue-tracker.md`.

**Creating or editing issues requires the `mpn1337` GitHub account.** The default `mathias-nissen_twoday` account is an Enterprise Managed User and gets a 403 on this repo. `GH_TOKEN` in the environment overrides stored logins, so run `gh` for issues like this (PowerShell):

```powershell
Remove-Item Env:GH_TOKEN -ErrorAction SilentlyContinue
gh auth switch --user mpn1337
gh issue create --repo mpn1337/manual-data-entry-dbx-app ...
```

Use `gh` (not the built-in issue tool, which uses the other account). Switch back with `gh auth switch --user mathias-nissen_twoday` afterwards.

### Triage labels

Five canonical triage labels help route work. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

## Coding standards

Follow `CODING_STANDARDS.md` for structure, dependency rules and conventions. Run `uv run ruff check src tests` and `uv run pytest` before deploying.
