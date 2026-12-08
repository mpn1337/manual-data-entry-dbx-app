import os

import pytest

pytest.importorskip("dash_ag_grid")
os.environ.setdefault("MDE_TABLES", "tables")
os.environ.setdefault("DATABRICKS_HOST", "https://example.invalid")

from mde import app as ui  # noqa: E402


def _walk(node):
    yield node
    children = getattr(node, "children", None)
    for child in children if isinstance(children, (list, tuple)) else [children]:
        if child is not None and not isinstance(child, str):
            yield from _walk(child)


def _by_id(root, id_):
    return next(n for n in _walk(root) if getattr(n, "id", None) == id_)


@pytest.fixture
def rendered(monkeypatch):
    monkeypatch.setattr(ui, "_visible", lambda token: list(ui.TABLES.values()))
    with ui.app.server.test_request_context(headers={"x-forwarded-access-token": "t", "x-forwarded-email": "a@b.c"}):
        return ui.layout()


def test_status_messages_are_announced_to_screen_readers(rendered):
    assert _by_id(rendered, "status").role == "status"
    assert _by_id(rendered, "msg").role == "status"
    assert _by_id(rendered, "count").role == "status"


def test_page_declares_language():
    assert '<html lang="en">' in ui.app.index_string


def test_nav_radios_stay_keyboard_focusable():
    assert ".nav input { display:none; }" not in ui.CSS
    assert ":focus-visible" in ui.CSS
