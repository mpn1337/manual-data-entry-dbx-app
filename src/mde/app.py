"""Dash app: read-only spreadsheet workbench (layout A)."""

import os
from pathlib import Path

import dash
import dash_ag_grid as dag
from dash import Input, Output, dcc, html
from flask import has_request_context, request

from mde.config import load_tables
from mde.db import fetch_rows, user_groups
from mde.grid import accessible_tables, column_defs, role_for

TABLES = {t.name: t for t in load_tables(Path(os.environ.get("MDE_TABLES", "tables")))}

app = dash.Dash(__name__, title="Manual data entry v2", suppress_callback_exceptions=True)
server = app.server

CSS = """
.managed-cell { background-color: #f0f0f0; color: #888; }
.va { display: flex; font-family: sans-serif; height: 100vh; }
.va-side { width: 220px; background: #1b2a3a; color: #fff; padding: 12px; }
.va-side h3 { margin-top: 0; }
.nav-btn { display: block; width: 100%; margin: 4px 0; text-align: left; }
.va-main { flex: 1; padding: 16px; overflow: auto; }
.muted { color: #999; font-size: 12px; }
.toolbar { display: flex; align-items: center; gap: 12px; }
"""
app.index_string = app.index_string.replace("</head>", f"<style>{CSS}</style></head>")


def _identity() -> tuple[str | None, str | None]:
    return request.headers.get("x-forwarded-access-token"), request.headers.get("x-forwarded-email")


def _visible(token: str) -> list:
    groups = user_groups(os.environ["DATABRICKS_HOST"], token)
    return accessible_tables(list(TABLES.values()), groups)


def layout():
    if not has_request_context():  # Dash builds the layout once at startup to validate it
        return html.Div()
    token, email = _identity()
    if not token:
        return html.Div("Sign-in required: no user token was forwarded.")
    visible = _visible(token)
    return html.Div(className="va", children=[
        html.Aside(className="va-side", children=[
            html.H3("Data entry"),
            html.Div("Managed Tables", className="muted"),
            dcc.RadioItems(id="table", options=[t.name for t in visible],
                           value=visible[0].name if visible else None),
            html.Div(f"Signed in as {email}", className="muted"),
        ]),
        html.Main(className="va-main", children=[
            html.Div(className="toolbar", children=[
                html.H2(id="title"),
                html.Div(style={"flex": 1}),
                dcc.Checklist(id="showdel", options=[{"label": " show deleted", "value": "y"}], value=[]),
            ]),
            dag.AgGrid(id="grid", rowData=[], columnDefs=[],
                       defaultColDef={"flex": 1, "resizable": True, "sortable": True, "filter": True},
                       className="ag-theme-quartz", style={"height": "70vh", "width": "100%"}),
            html.Div(id="msg", className="muted"),
        ]),
    ])


app.layout = layout


@app.callback(Output("grid", "rowData"), Output("grid", "columnDefs"), Output("title", "children"),
              Output("msg", "children"), Input("table", "value"), Input("showdel", "value"))
def load(name, showdel):
    token, email = _identity()
    table = TABLES.get(name)
    if not token or table is None:
        return [], [], "", "No table selected."
    role = role_for(table, user_groups(os.environ["DATABRICKS_HOST"], token))
    if role is None:
        return [], [], "", "No access."
    rows = fetch_rows(table, role, token, email or "", bool(showdel))
    return rows, column_defs(table), table.name, f"{len(rows)} row(s)"


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("DATABRICKS_APP_PORT", 8050)))
