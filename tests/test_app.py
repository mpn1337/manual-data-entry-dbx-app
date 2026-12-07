import pytest
from flask import Flask
from mde import app as mod


def _find(node, id_):
    if getattr(node, "id", None) == id_:
        return node
    kids = getattr(node, "children", None)
    for k in kids if isinstance(kids, list) else [kids] if kids is not None else []:
        found = _find(k, id_)
        if found is not None:
            return found


@pytest.fixture
def grid(monkeypatch):
    monkeypatch.setattr(mod, "_visible", lambda token: [])
    with mod.app.server.test_request_context(headers={"x-forwarded-access-token": "t", "x-forwarded-email": "a@b.c"}):
        return _find(mod.layout(), "grid")


def test_grid_shows_loading_overlay_until_rows_arrive(grid):
    assert grid.rowData is None


def test_grid_height_is_viewport_relative(grid):
    assert "vh" in grid.style["height"] and "calc" in grid.style["height"]


def test_grid_has_empty_state_overlay_text(grid):
    assert "No rows" in grid.dashGridOptions["overlayNoRowsTemplate"]


def test_empty_table_returns_no_rows_and_clear_message(monkeypatch):
    table = next(iter(mod.TABLES.values()))
    monkeypatch.setattr(mod, "_context", lambda name: ("t", "e", table, "r"))
    monkeypatch.setattr(mod, "fetch_rows", lambda *a, **k: ([], {}))
    monkeypatch.setattr(mod, "column_defs", lambda *a, **k: [])
    out = mod.load(table.name, [], None, 0)
    assert out[0] == [] and out[3] == "0 row(s)"
