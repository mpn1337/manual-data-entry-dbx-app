# Domain docs

This repository uses **single-context** domain documentation: one shared vocabulary and one architecture decision record (ADR) folder at the repo root.

## Glossary

`GLOSSARY.md` at the repo root defines the shared vocabulary for this codebase. When agents read issues, write specs, or implement code, they should consult the glossary to use terms consistently with the team.

If the glossary doesn't yet exist, create it:

```markdown
# Glossary

## Term name

Short definition. Add entries as your domain vocabulary grows.
```

## Architecture decision records

`docs/adr/` holds architecture decision records (ADRs) in the format `NNNN-short-title.md` (e.g. `0001-use-postgres.md`).

When agents propose architectural changes, they should read relevant ADRs to understand prior decisions and their rationale.

## Multi-context domains

If this becomes a monorepo with multiple semi-independent packages or services, convert to multi-context:

1. Create `GLOSSARY-MAP.md` at the root listing each context.
2. Create a per-context `GLOSSARY.md` in each context folder.
3. Update this file to describe the layout.
