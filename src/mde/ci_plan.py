"""CI entry point: compare two table directories, write the plan comment, exit non-zero when gated."""

import argparse
import sys
from pathlib import Path

from mde.config import load_tables
from mde.schema_diff import classify, gate, render_plan

MARKER = "<!-- schema-plan -->"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", type=Path, required=True, help="tables directory on the base branch (may be empty)")
    p.add_argument("--head", type=Path, required=True, help="tables directory on the PR branch")
    p.add_argument("--labels", default="", help="comma-separated PR labels")
    p.add_argument("--output", type=Path, required=True, help="file to write the plan comment to")
    args = p.parse_args(argv)

    base = load_tables(args.base) if args.base.is_dir() and any(args.base.glob("*.yaml")) else []
    changes = classify(base, load_tables(args.head))
    problems = gate(changes, {x.strip() for x in args.labels.split(",") if x.strip()})

    body = [MARKER, "## Schema plan", "", render_plan(changes)]
    if problems:
        body += ["", "### Blocking", *(f"- {x}" for x in problems)]
    args.output.write_text("\n".join(body) + "\n", encoding="utf-8")
    for x in problems:
        print(f"::error::{x}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
