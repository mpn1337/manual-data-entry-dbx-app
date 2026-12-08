"""Enforces the dependency boundaries documented in CODING_STANDARDS.md."""

import ast
from pathlib import Path

SRC = Path(__file__).parent.parent / "src" / "mde"

# package/module -> top-level packages it must not import
FORBIDDEN = {
    "config.py": {"dash", "flask", "psycopg", "databricks", "mde.ui", "mde.infra", "mde.repository"},
    "ddl.py": {"dash", "flask", "psycopg", "databricks", "mde.ui", "mde.infra", "mde.repository"},
    "schema_diff.py": {"dash", "flask", "psycopg", "databricks", "mde.ui", "mde.infra", "mde.repository"},
    "edits.py": {"dash", "flask", "databricks", "mde.ui", "mde.infra", "mde.repository"},
    "importing.py": {"dash", "flask", "databricks", "mde.ui", "mde.infra", "mde.repository"},
    "grid.py": {"dash", "flask", "psycopg", "databricks", "mde.ui", "mde.infra", "mde.repository"},
    "state.py": {"dash", "flask", "psycopg", "databricks", "mde.ui", "mde.infra", "mde.repository"},
    "history.py": {"dash", "flask", "psycopg", "databricks", "mde.ui", "mde.infra", "mde.repository"},
    "repository.py": {"dash", "flask", "databricks", "mde.ui"},
    "infra": {"dash", "flask", "mde.ui", "mde.repository"},
}


def _imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def _violates(imported: str, banned: set[str]) -> bool:
    return any(imported == b or imported.startswith(b + ".") for b in banned)


def test_dependency_boundaries():
    problems = []
    for target, banned in FORBIDDEN.items():
        path = SRC / target
        files = [path] if path.is_file() else list(path.rglob("*.py"))
        for f in files:
            problems += [f"{f.name} imports {i}" for i in _imports(f) if _violates(i, banned)]
    assert not problems


def test_no_inline_styling_or_scripts_in_python():
    for f in SRC.rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert "<style>" not in text, f.name
        assert "window." not in text, f.name


def test_app_builds_with_assets():
    from mde.app import app

    assets = Path(app.config.assets_folder)
    assert (assets / "app.css").is_file() and (assets / "clientside.js").is_file()
