import os
from pathlib import Path

import pytest

pytest.importorskip("dash_ag_grid")
os.environ.setdefault("MDE_TABLES", "tables")
os.environ.setdefault("DATABRICKS_HOST", "https://example.invalid")

from mde.app import app
from mde.config import load_tables
from mde.ui.layout import workbench

CSS = (Path(__file__).parent.parent / "src" / "mde" / "assets" / "app.css").read_text(encoding="utf-8")


def _walk(node):
    yield node
    children = getattr(node, "children", None)
    for child in children if isinstance(children, (list, tuple)) else [children]:
        if child is not None and not isinstance(child, str):
            yield from _walk(child)


def _by_id(root, id_):
    return next(n for n in _walk(root) if getattr(n, "id", None) == id_)


@pytest.fixture
def rendered():
    tables = {t.name: t for t in load_tables(Path("tables"))}
    return workbench(tables, list(tables), "a@b.c")


def test_status_messages_are_announced_to_screen_readers(rendered):
    assert _by_id(rendered, "status").role == "status"
    assert _by_id(rendered, "msg").role == "status"
    assert _by_id(rendered, "count").role == "status"


def test_history_panel_sits_above_the_grid_so_it_is_not_pushed_off_screen(rendered):
    main = next(n for n in _walk(rendered) if getattr(n, "className", None) == "va-main")
    classes = [str(getattr(c, "className", "")) for c in main.children]
    ids = [getattr(c, "id", None) for c in main.children]
    assert ids.index("history-panel") < classes.index("grid-wrap")


def test_page_declares_language():
    assert '<html lang="en">' in app.index_string


def test_nav_radios_stay_keyboard_focusable():
    assert ".nav input { display:none; }" not in CSS
    assert ":focus-visible" in CSS
