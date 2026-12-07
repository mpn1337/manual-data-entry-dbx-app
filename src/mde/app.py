"""Dash app: read-only spreadsheet workbench (layout A)."""

import os
import uuid
from pathlib import Path

import dash
import dash_ag_grid as dag
import psycopg
from dash import Input, Output, State, callback_context, dcc, html, no_update
from flask import has_request_context, request

from mde.config import load_tables
from mde.db import fetch_history, fetch_rows, save_changes, user_groups
from mde.edits import describe_db_error, diff
from mde.grid import accessible_tables, column_defs, role_for

TABLES = {t.name: t for t in load_tables(Path(os.environ.get("MDE_TABLES", "tables")))}

app = dash.Dash(__name__, title="Manual data entry v2", suppress_callback_exceptions=True)
server = app.server

CSS = """
.managed-cell { background-color: #f0f0f0; color: #888; }
body { margin: 0; }
.va { display: flex; font-family: "Segoe UI", system-ui, sans-serif; height: 100vh; color: #1f2933; background: #f6f7f9; }
.va-side { width: 232px; background: #1b2a3a; color: #e6ebf0; padding: 16px 12px; display: flex; flex-direction: column; gap: 8px; }
.va-side h3 { margin: 0 0 8px; font-size: 16px; }
.va-side label { display: block; padding: 7px 10px; border-radius: 6px; cursor: pointer; }
.va-side label:hover { background: #26394d; }
.va-side input[type=radio] { margin-right: 8px; }
.va-side .muted { color: #9fb0c0; text-transform: uppercase; letter-spacing: .04em; font-size: 11px; }
.va-side .who { margin-top: auto; text-transform: none; letter-spacing: 0; word-break: break-all; }
.va-main { flex: 1; padding: 20px 24px; overflow: auto; min-width: 0; }
.va-main h2 { margin: 0 12px 0 0; font-size: 20px; }
.muted { color: #6b7785; font-size: 12px; }
.row-dirty { background-color: #fff6d6 !important; }
.row-deleted { text-decoration: line-through; color: #999; }
.error { color: #b00020; margin-top: 8px; }
.toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
.toolbar button { padding: 6px 12px; border: 1px solid #c5ccd4; border-radius: 6px; background: #fff; cursor: pointer; font: inherit; }
.toolbar button:hover:not(:disabled) { background: #eef1f4; }
.toolbar button:disabled { opacity: .45; cursor: not-allowed; }
.toolbar button:focus-visible, .va-side label:focus-within { outline: 2px solid #2f6fdb; outline-offset: 2px; }
.toolbar #save { background: #2f6fdb; border-color: #2f6fdb; color: #fff; }
.toolbar #save:hover:not(:disabled) { background: #2559b3; }
#count { font-size: 13px; color: #6b7785; margin-left: 4px; }
.grid-empty { color: #6b7785; font-size: 14px; }
#grid { border: 1px solid #d9dee4; border-radius: 6px; background: #fff; }
#history-panel table { border-collapse: collapse; font-size: 13px; background: #fff; }
#history-panel th, #history-panel td { border: 1px solid #e1e5ea; padding: 4px 8px; text-align: left; }
#history-panel th { background: #eef1f4; }
"""
app.index_string = app.index_string.replace("</head>", f"<style>{CSS}</style></head>")


def _identity() -> tuple[str | None, str | None]:
    return request.headers.get("x-forwarded-access-token"), request.headers.get("x-forwarded-email")


def _visible(token: str) -> list:
    groups = user_groups(os.environ["DATABRICKS_HOST"], token)
    return accessible_tables(list(TABLES.values()), groups)


GRID_OPTIONS = {
    "getRowId": "params.data._key",
    "undoRedoCellEditing": True,
    "undoRedoCellEditingLimit": 50,
    "rowSelection": "multiple",
    "suppressRowClickSelection": True,
    "overlayNoRowsTemplate": "<span class='grid-empty'>No rows to show. This table is empty or has no visible rows.</span>",
    "overlayLoadingTemplate": "<span class='grid-empty'>Loading rows...</span>",
    "rowClassRules": {"row-dirty": "!!params.data._dirty", "row-deleted": "!!params.data.is_deleted"},
}
BEFORE_UNLOAD = """
function(count) {
  window.onbeforeunload = count > 0 ? function(e) { e.preventDefault(); e.returnValue = ''; return ''; } : null;
  return window.dash_clientside.no_update;
}
"""


def layout():
    if not has_request_context():  # Dash builds the layout once at startup to validate it
        return html.Div()
    token, email = _identity()
    if not token:
        return html.Div("Sign-in required: no user token was forwarded.")
    visible = _visible(token)
    names = [t.name for t in visible]
    return html.Div(className="va", children=[
        dcc.Store(id="orig", data={}), dcc.Store(id="edits", data={}), dcc.Store(id="reload", data=0),
        dcc.Store(id="visible", data=names), html.Div(id="beforeunload", style={"display": "none"}),
        html.Aside(className="va-side", children=[
            html.H3("Data entry"),
            html.Div("Managed Tables", className="muted"),
            dcc.RadioItems(id="table", options=names, value=names[0] if names else None),
            html.Div(f"Signed in as {email}", className="muted who"),
        ]),
        html.Main(className="va-main", children=[
            html.Div(className="toolbar", children=[
                html.H2(id="title"),
                html.Button("Add row", id="add"), html.Button("Delete selected", id="delete"), html.Button("History", id="history"),
                html.Button("Discard", id="discard", disabled=True), html.Button("Save", id="save", disabled=True),
                html.Span(id="count", children="No unsaved changes"),
                html.Div(style={"flex": 1}),
                dcc.Checklist(id="showdel", options=[{"label": " show deleted", "value": "y"}], value=[]),
            ]),
            dag.AgGrid(id="grid", rowData=None, columnDefs=[], dashGridOptions=GRID_OPTIONS,
                       defaultColDef={"flex": 1, "resizable": True, "sortable": True, "filter": True},
                       className="ag-theme-quartz", style={"height": "calc(100vh - 230px)", "minHeight": "240px", "width": "100%"}),
            html.Div(id="msg", className="muted"),
            html.Div(id="status"),
            html.Div(id="history-panel"),
        ]),
    ])


app.layout = layout

app.clientside_callback(BEFORE_UNLOAD, Output("beforeunload", "children"), Input("count", "data-count"),
                        prevent_initial_call=True)


def _prepare(row: dict) -> dict:
    return {**row, "_key": str(row["id"]), "_new": False, "_dirty": False}


def _context(name):
    """(token, email, table, role) for the request, or None if the user can't use the table."""
    token, email = _identity()
    table = TABLES.get(name)
    if not token or table is None:
        return None
    role = role_for(table, user_groups(os.environ["DATABRICKS_HOST"], token))
    return None if role is None else (token, email or "", table, role)


@app.callback(Output("grid", "rowData"), Output("grid", "columnDefs"), Output("title", "children"),
              Output("msg", "children"), Output("orig", "data"), Output("edits", "data", allow_duplicate=True),
              Input("table", "value"), Input("showdel", "value"), Input("discard", "n_clicks"),
              Input("reload", "data"), prevent_initial_call="initial_duplicate", allow_duplicate=True)
def load(name, showdel, _discard, _reload):
    ctx = _context(name)
    if ctx is None:
        return [], [], "", "No table selected or no access.", {}, {}
    token, email, table, role = ctx
    try:
        rows, lookups = fetch_rows(table, role, token, email, bool(showdel), TABLES)
    except psycopg.Error as e:
        return [], [], table.name, f"Could not load {table.name}: {_db_message(e)}", {}, {}
    rows = [_prepare(r) for r in rows]
    can_edit = table.name in {t.name for t in TABLES.values() if role in t.access.edit}
    return (rows, column_defs(table, lookups, can_edit), table.name, f"{len(rows)} row(s)",
            {r["_key"]: r for r in rows}, {})


def _db_message(e: psycopg.Error) -> str:
    return describe_db_error(e.sqlstate, str(e).splitlines()[0] if str(e) else type(e).__name__)


def _is_dirty(table, orig, row) -> bool:
    return bool(diff(table, orig, {row["_key"]: row})) or (row["_key"] not in orig and not row.get("is_deleted"))


@app.callback(Output("edits", "data"), Output("grid", "rowTransaction"),
              Input("grid", "cellValueChanged"), Input("add", "n_clicks"), Input("delete", "n_clicks"),
              State("edits", "data"), State("orig", "data"), State("table", "value"), State("grid", "selectedRows"),
              prevent_initial_call=True)
def track(changed, _add, _delete, edits, orig, name, selected):
    table = TABLES.get(name)
    trigger = callback_context.triggered_id
    if table is None:
        return no_update, no_update
    edits, update, add, remove = dict(edits or {}), [], [], []

    def mark(row):
        row = {k: v for k, v in row.items() if k != "_dirty"}
        dirty = _is_dirty(table, orig, row)
        if dirty:
            edits[row["_key"]] = row
        else:
            edits.pop(row["_key"], None)
        return {**row, "_dirty": dirty}

    if trigger == "grid":
        events = changed if isinstance(changed, list) else [changed]
        update = [mark(e["data"]) for e in events if e and e.get("data")]
    elif trigger == "add":
        row = {"_key": "new-" + uuid.uuid4().hex, "_new": True, "id": None, "is_deleted": False,
               **{c.name: None for c in table.columns}}
        edits[row["_key"]] = row
        add = [{**row, "_dirty": True}]
    elif trigger == "delete":
        for row in selected or []:
            if row.get("_new"):
                edits.pop(row["_key"], None)
                remove.append(row)
            else:
                update.append(mark({**row, "is_deleted": True}))
    tx = {k: v for k, v in (("update", update), ("add", add), ("remove", remove)) if v}
    return edits, (tx if tx else no_update)


@app.callback(Output("count", "children"), Output("count", "data-count"), Output("save", "disabled"),
              Output("discard", "disabled"), Output("table", "options"),
              Input("edits", "data"), State("orig", "data"), State("table", "value"), State("visible", "data"))
def summarize(edits, orig, name, visible):
    table = TABLES.get(name)
    n = 0
    if table is not None and edits:
        cs = diff(table, orig or {}, edits)
        n = len(cs.inserts) + len(cs.updates) + len(cs.deletes)
    options = [{"label": v, "value": v, "disabled": n > 0 and v != name} for v in visible or []]
    return (f"{n} unsaved change(s)" if n else "No unsaved changes"), n, n == 0, n == 0, options


@app.callback(Output("status", "children"), Output("reload", "data"),
              Input("save", "n_clicks"), State("edits", "data"), State("orig", "data"), State("table", "value"),
              State("reload", "data"), prevent_initial_call=True)
def save(_n, edits, orig, name, reload):
    ctx = _context(name)
    if ctx is None:
        return html.Div("No access.", className="error"), no_update
    token, email, table, role = ctx
    try:
        errors = save_changes(table, TABLES, role, token, email, orig or {}, edits or {})
    except psycopg.Error as e:
        return html.Div(f"Nothing was saved. Your edits are kept. {_db_message(e)}", className="error"), no_update
    if errors:
        items = []
        for key, msgs in errors.items():
            row = (edits or {}).get(key, {})
            label = ", ".join(str(row.get(k)) for k in table.business_key) if row else "batch"
            items += [html.Li(f"{label}: {m}") for m in msgs]
        return html.Div([html.B("Nothing was saved. Your edits are kept."), html.Ul(items)],
                        className="error"), no_update
    return "Saved.", (reload or 0) + 1


@app.callback(Output("history-panel", "children"),
              Input("history", "n_clicks"), Input("table", "value"), Input("reload", "data"),
              State("grid", "selectedRows"), prevent_initial_call=True)
def show_history(_n, name, _reload, selected):
    if callback_context.triggered_id != "history":
        return None
    ctx = _context(name)
    if ctx is None:
        return html.Div("No access.", className="error")
    rows = [r for r in selected or [] if not r.get("_new")]
    if len(rows) != 1:
        return html.Div("Select exactly one saved row to see its Change History.", className="muted")
    token, _email, table, role = ctx
    try:
        lines = fetch_history(table, int(rows[0]["id"]), role, token)
    except psycopg.Error as e:
        return html.Div(f"Could not load Change History: {_db_message(e)}", className="error")
    if not lines:
        return html.Div("No Change History for this row.", className="muted")
    cols = ("changed_at", "changed_by", "operation", "column", "old", "new")
    return html.Div([
        html.H4("Change History"),
        html.Table([html.Thead(html.Tr([html.Th(c) for c in cols])),
                    html.Tbody([html.Tr([html.Td(l[c]) for c in cols]) for l in lines])]),
    ])


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("DATABRICKS_APP_PORT", 8050)))