# Issue tracker

Issues for this repository live in [GitHub Issues](https://github.com/mpn1337/manual-data-entry-dbx-app/issues).

Skills like `to-tickets`, `triage`, and `to-spec` create and read issues using the `gh` CLI. When you ask an Agent to file a ticket, it uses `gh issue create`.

## Creating issues

```bash
gh issue create --title "Issue title" --body "Issue description" --label "needs-triage"
```

## Reading issues

The `triage` skill reads all open issues and helps route them based on labels.

## Pull requests as a request surface

By default, PRs are not included in the triage queue. If you want to include external PRs (from contributors), set `include_prs: true` in this file and restart the skill.
