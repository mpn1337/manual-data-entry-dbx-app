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


def test_history_drawer_is_a_labelled_dialog(rendered):
    drawer = _by_id(rendered, "history-dialog")
    assert drawer.to_plotly_json()["props"]["aria-labelledby"] == "history-title"


def test_page_declares_language():
    assert '<html lang="en">' in app.index_string


def test_nav_radios_stay_keyboard_focusable():
    assert ".nav input { display:none; }" not in CSS
    assert ":focus-visible" in CSS


def test_import_dialog_is_labelled_and_apply_starts_disabled(rendered):
    dialog = _by_id(rendered, "import-dialog")
    assert dialog.to_plotly_json()["props"]["aria-labelledby"] == "import-title"
    assert _by_id(rendered, "import-title") is not None
    assert _by_id(rendered, "import-apply").disabled is True
    assert _by_id(rendered, "import-error").role == "alert"


def test_import_preview_tabs_and_blocked_state():
    from io import BytesIO

    from openpyxl import Workbook

    from mde.importing import preview
    from mde.ui.import_preview import apply_disabled, apply_label, preview_view

    table = {t.name: t for t in load_tables(Path("tables"))}["currency"]
    wb = Workbook()
    wb.active.append(["currency_code", "description"])
    wb.active.append(["EUR", "Euro"])
    wb.active.append(["abc", "bad"])
    buf = BytesIO()
    wb.save(buf)
    blocked = preview(table, buf.getvalue(), {}, {})
    view = preview_view(table, blocked)
    tabs = [n for n in _walk(view) if getattr(n, "role", None) == "tab"]
    assert [t.children for t in tabs][-1] == "Invalid (1)"
    assert any(getattr(n, "role", None) == "alert" for n in _walk(view))
    assert apply_disabled(blocked)

    wb.active.delete_rows(3)
    buf = BytesIO()
    wb.save(buf)
    ok = preview(table, buf.getvalue(), {}, {})
    assert not apply_disabled(ok) and apply_label(ok) == "Apply 1 changes"
