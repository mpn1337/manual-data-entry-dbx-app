---
name: gh-as-mpn1337
description: Push, create issues or PRs, or edit labels on mpn1337/manual-data-entry-dbx-app. The default gh account gets a 403 here, so use this procedure for every write to GitHub.
---

# gh as mpn1337

The default `mathias-nissen_twoday` account is an Enterprise Managed User and gets a 403 on this repo. Every GitHub write (`git push`, `gh issue`, `gh pr`, `gh label`) runs as `mpn1337`. Use `gh`, not the built-in issue tool.

## Steps

1. Switch account. `GH_TOKEN` overrides stored logins, so clear it first:

```powershell
Remove-Item Env:GH_TOKEN -ErrorAction SilentlyContinue
gh auth switch --user mpn1337
gh auth status
```

2. Run the `gh` command, or push with token auth (git caches credentials incorrectly):

```powershell
$token = & { $env:GH_TOKEN = ""; gh auth token }
git push "https://oauth2:$token@github.com/mpn1337/manual-data-entry-dbx-app.git" <branch>
```

If the push still fails, clear the cached entries and retry:

```powershell
cmdkey /delete:git:https://github.com
cmdkey /delete:"LegacyGeneric:target=git:https://github.com/mpn1337/manual-data-entry-dbx-app.git"
```

3. Done when the write succeeded and `gh auth switch --user mathias-nissen_twoday` has run.
