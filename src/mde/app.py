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
from mde.edits import by_column, clear_cell_error, describe_db_error, diff
from mde.grid import accessible_tables, column_defs, role_for
from mde.state import changed_columns, save_state, selection_state, unsaved_summary

TABLES = {t.name: t for t in load_tables(Path(os.environ.get("MDE_TABLES", "tables")))}

app = dash.Dash(__name__, title="Manual data entry v2", suppress_callback_exceptions=True)
server = app.server

CSS = """
:root { --ink:#1f2933; --mute:#6b7785; --line:#e3e7ec; --accent:#1f5fbf; --warn:#fff3c4; --err:#b42318; --ok:#157347; }
body { margin:0; }
.va { display:flex; font-family:"Segoe UI",system-ui,sans-serif; font-size:14px; color:var(--ink); height:100vh; }
.va-side { width:216px; background:#17222e; color:#cbd5e0; padding:16px 8px; display:flex; flex-direction:column; flex-shrink:0; }
.va-side h3 { margin:0 8px 16px; color:#fff; font-size:15px; font-weight:600; }
.side-label { margin:0 8px 6px; font-size:11px; text-transform:uppercase; letter-spacing:.06em; color:#7d8b9a; }
.nav { display:flex; flex-direction:column; gap:2px; flex:1; }
.nav label { display:flex; align-items:center; gap:8px; padding:6px 8px; border-radius:4px; cursor:pointer; border-left:3px solid transparent; }
.nav label:hover { background:#223142; }
.nav input { display:none; }
.nav label::before { content:"\\25A6"; font-size:14px; color:#7d8b9a; }
.nav label:has(input:checked) { background:#2a3d52; color:#fff; border-left-color:#5aa0ff; }
.nav label:has(input:checked)::before { color:#5aa0ff; }
.nav label:has(input:disabled) { opacity:.4; cursor:not-allowed; }
.side-user { margin:8px; font-size:12px; color:#7d8b9a; overflow:hidden; text-overflow:ellipsis; }
.va-main { flex:1; padding:16px 24px; overflow:auto; background:#fff; min-width:0; }
.toolbar { display:flex; align-items:center; gap:8px; margin-bottom:12px; flex-wrap:wrap; }
.toolbar h2 { margin:0 16px 0 0; font-size:20px; font-weight:600; }
.btn { font:inherit; padding:6px 12px; border:1px solid #c5ccd4; background:#fff; border-radius:4px; cursor:pointer; color:var(--ink); }
.btn:hover:not(:disabled) { background:#f2f5f8; }
.btn:disabled { opacity:.45; cursor:not-allowed; }
.btn-primary { background:var(--accent); border-color:var(--accent); color:#fff; }
.btn-primary:hover:not(:disabled) { background:#184f9f; }
.btn-danger { color:var(--err); }
.sep { width:1px; height:22px; background:var(--line); margin:0 4px; }
.save-state { font-size:13px; color:var(--mute); padding:0 4px; }
.save-state.dirty { color:#8a5a00; font-weight:600; }
.save-state.dirty::before { content:"\\25CF "; color:#e0a100; }
.showdel { display:flex; align-items:center; gap:6px; color:var(--mute); }
.muted { color:var(--mute); font-size:12px; }
.notice { margin-top:10px; padding:8px 12px; border-radius:4px; font-size:13px; border-left:3px solid; }
.notice.ok { background:#e8f5ee; color:var(--ok); border-color:var(--ok); }
.notice.err { background:#fdecea; color:var(--err); border-color:var(--err); }
.notice ul { margin:4px 0 0; padding-left:18px; }
.ag-theme-quartz { --ag-font-size:13px; --ag-grid-size:5px; --ag-header-background-color:#f6f8fa; }
.cell-editable { background:#fff; }
.cell-readonly, .managed-cell { background:#f6f7f9; color:#5f6b78; }
.managed-cell { font-size:12px; }
.managed-header { color:#7d8b9a; font-style:italic; }
.num { font-variant-numeric:tabular-nums; }
.cell-changed { background:var(--warn) !important; box-shadow:inset 3px 0 0 #e0a100; }
.cell-error { background:#fdecea !important; box-shadow:inset 0 0 0 2px var(--err); }
.cell-invalid { background:#fdecea !important; box-shadow:inset 0 0 0 1px var(--err); }
.row-new .cell-editable { box-shadow:inset 0 -1px 0 var(--accent); }
.row-new { background:#eef5ff; }
.row-deleted { background:#fafafa; color:#98a2ad; text-decoration:line-through; font-style:italic; }
.row-deleted .managed-cell { background:#f1f1f1; }
.empty { text-align:center; color:var(--mute); padding:24px; }
.empty b { display:block; color:var(--ink); font-size:15px; margin-bottom:4px; }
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
    "rowClassRules": {"row-new": "!!params.data._new", "row-deleted": "!!params.data.is_deleted"},
    "overlayNoRowsTemplate": "<div class='empty'><b>No rows yet</b>Use “+ Add row” to create the first one.</div>",
    "tooltipShowDelay": 300,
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
            html.Div("Tables", className="side-label"),
            dcc.RadioItems(id="table", options=names, value=names[0] if names else None, className="nav"),
            html.Div(f"Signed in as {email}", className="side-user"),
        ]),
        html.Main(className="va-main", children=[
            html.Div(className="toolbar", children=[
                html.H2(id="title"),
                html.Button("+ Add row", id="add", className="btn btn-primary"),
                html.Button("Delete selected", id="delete", className="btn btn-danger", disabled=True),
                html.Button("History", id="history", className="btn", disabled=True),
                html.Div(className="sep"),
                html.Span(id="count", className="save-state", children="No unsaved changes"),
                html.Button("Discard", id="discard", className="btn", disabled=True),
                html.Button("Save", id="save", className="btn btn-primary", disabled=True),
                html.Div(style={"flex": 1}),
                dcc.Checklist(id="showdel", className="showdel", options=[{"label": " Show deleted rows", "value": "y"}],
                              value=[]),
            ]),
            dag.AgGrid(id="grid", rowData=[], columnDefs=[], dashGridOptions=GRID_OPTIONS,
                       defaultColDef={"resizable": True, "sortable": True, "filter": True, "tooltipShowDelay": 300},
                       columnSize="autoSize", columnSizeOptions={"skipHeader": False},
                       className="ag-theme-quartz", style={"height": "65vh", "width": "100%"}),
            html.Div(id="msg", className="muted", style={"marginTop": "6px"}),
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
        row = {k: v for k, v in row.items() if k not in ("_dirty", "_changed")}
        before = orig.get(row["_key"])
        row["_changed"] = changed_columns(table, row, before)
        dirty = _is_dirty(table, orig, row)
        if dirty:
            edits[row["_key"]] = row
        else:
            edits.pop(row["_key"], None)
        return {**row, "_dirty": dirty}

    if trigger == "grid":
        events = changed if isinstance(changed, list) else [changed]
        update = [mark(clear_cell_error(e["data"], e.get("colId"))) for e in events if e and e.get("data")]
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


@app.callback(Output("delete", "disabled"), Output("history", "disabled"), Input("grid", "selectedRows"))
def update_selection(selected):
    s = selection_state(len(selected or []))
    return s["delete_disabled"], s["history_disabled"]


@app.callback(Output("count", "children"), Output("count", "data-count"), Output("save", "disabled"),
              Output("discard", "disabled"), Output("table", "options"), Output("count", "className"),
              Input("edits", "data"), State("orig", "data"), State("table", "value"), State("visible", "data"))
def summarize(edits, orig, name, visible):
    table = TABLES.get(name)
    n = 0
    if table is not None and edits:
        cs = diff(table, orig or {}, edits)
        n = len(cs.inserts) + len(cs.updates) + len(cs.deletes)
    options = [{"label": v, "value": v, "disabled": n > 0 and v != name} for v in visible or []]
    text, class_name = unsaved_summary(n)
    s = save_state(n)
    return text, n, s["save_disabled"], s["discard_disabled"], options, class_name


@app.callback(Output("status", "children"), Output("reload", "data"),
              Output("grid", "rowTransaction", allow_duplicate=True),
              Input("save", "n_clicks"), State("edits", "data"), State("orig", "data"), State("table", "value"),
              State("reload", "data"),
              running=[(Output("save", "disabled"), True, False), (Output("discard", "disabled"), True, False),
                       (Output("save", "children"), "Saving…", "Save")],
              prevent_initial_call=True)
def save(_n, edits, orig, name, reload):
    ctx = _context(name)
    if ctx is None:
        return html.Div("No access.", className="notice err"), no_update, no_update
    token, email, table, role = ctx
    try:
        errors = save_changes(table, TABLES, role, token, email, orig or {}, edits or {})
    except psycopg.Error as e:
        return html.Div(f"Nothing was saved. Your edits are kept. {_db_message(e)}", className="notice err"), no_update, no_update
    if errors:
        cols, rest = by_column(table, errors)
        marked = [{**row, "_errors": cols.get(key, {})} for key, row in (edits or {}).items()]
        items = []
        for key, msgs in rest.items():
            row = (edits or {}).get(key, {})
            label = ", ".join(str(row.get(k)) for k in table.business_key) if row else "batch"
            items += [html.Li(f"{label}: {m}") for m in msgs]
        n = sum(len(c) for c in cols.values())
        body = [html.B("Nothing was saved. Your edits are kept.")]
        if n:
            body.append(html.Div(f"{n} cell(s) are marked in the grid; hover a marked cell for the reason."))
        if items:
            body.append(html.Ul(items))
        return html.Div(body, className="notice err"), no_update, ({"update": marked} if marked else no_update)
    cs = diff(table, orig or {}, edits or {})
    n = len(cs.inserts) + len(cs.updates) + len(cs.deletes)
    return html.Div(f"Saved {n} change(s).", className="notice ok"), (reload or 0) + 1, no_update


@app.callback(Output("history-panel", "children"),
              Input("history", "n_clicks"), Input("table", "value"), Input("reload", "data"),
              State("grid", "selectedRows"), prevent_initial_call=True)
def show_history(_n, name, _reload, selected):
    if callback_context.triggered_id != "history":
        return None
    ctx = _context(name)
    if ctx is None:
        return html.Div("No access.", className="notice err")
    rows = [r for r in selected or [] if not r.get("_new")]
    if len(rows) != 1:
        return html.Div("Select exactly one saved row to see its Change History.", className="muted")
    token, _email, table, role = ctx
    try:
        lines = fetch_history(table, int(rows[0]["id"]), role, token)
    except psycopg.Error as e:
        return html.Div(f"Could not load Change History: {_db_message(e)}", className="notice err")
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