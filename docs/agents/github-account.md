# GitHub writes need the `mpn1337` account

The default `mathias-nissen_twoday` account is an Enterprise Managed User and gets a 403 on push and on issue writes in this repo. `GH_TOKEN` in the environment overrides stored logins, so clear it first.

```powershell
Remove-Item Env:GH_TOKEN -ErrorAction SilentlyContinue
gh auth switch --user mpn1337
gh auth status   # verify mpn1337 is active
```

Use `gh` for issues (the built-in issue tool uses the other account):

```powershell
gh issue create --repo mpn1337/manual-data-entry-dbx-app ...
```

## Push

git may cache credentials incorrectly; push with token auth:

```powershell
$token = & { $env:GH_TOKEN = ""; gh auth token }
git remote set-url origin "https://oauth2:$token@github.com/mpn1337/manual-data-entry-dbx-app.git"
git push
git remote set-url origin "https://github.com/mpn1337/manual-data-entry-dbx-app.git"
```

If that fails, clear cached Windows Credential Manager entries and retry:

```powershell
cmdkey /delete:git:https://github.com
cmdkey /delete:"LegacyGeneric:target=git:https://github.com/mpn1337/manual-data-entry-dbx-app.git"
```

## Afterwards

Switch back: `gh auth switch --user mathias-nissen_twoday`
