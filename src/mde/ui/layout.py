"""Page layout. Pure construction of components; no data access beyond the injected table list."""

import dash_ag_grid as dag
from dash import dcc, html

from mde.config import Table
from mde.state import table_lock_reason
from mde.ui import history_drawer, import_preview

GRID_OPTIONS = {
    "getRowId": "params.data._key",
    "singleClickEdit": True,
    "stopEditingWhenCellsLoseFocus": True,
    "undoRedoCellEditing": True,
    "undoRedoCellEditingLimit": 50,
    "rowSelection": {"mode": "multiRow", "checkboxes": True, "headerCheckbox": True, "enableClickSelection": False},
    "rowClassRules": {"row-new": "!!params.data._new", "row-deleted": "!!params.data.is_deleted"},
    "overlayNoRowsTemplate": "<div class='empty'><b>No rows yet</b>Use “+ Add row” to create the first one.</div>",
    "tooltipShowDelay": 300,
}


def table_options(tables: dict[str, Table], names: list[str], active: str | None, n_changes: int) -> list[dict]:
    """Sidebar radio options; other tables are locked while there are unsaved changes."""
    options = []
    for name in names:
        lock = table_lock_reason(name, active, n_changes)
        desc = tables[name].description
        label = html.Span(
            [
                html.Span(name, className="nav-name"),
                html.Span(desc, className="nav-desc") if desc else None,
                html.Span(lock, className="nav-lock") if lock else None,
            ]
        )
        options.append({"label": label, "value": name, "disabled": lock is not None})
    return options


def sidebar(tables: dict[str, Table], names: list[str], email: str | None) -> html.Aside:
    active = names[0] if names else None
    return html.Aside(
        className="va-side",
        children=[
            html.H3("Data entry"),
            html.Div("Tables", className="side-label"),
            dcc.RadioItems(id="table", options=table_options(tables, names, active, 0), value=active, className="nav"),
            html.Div(f"Signed in as {email}", className="side-user"),
        ],
    )


def page_head() -> html.Div:
    return html.Div(
        className="page-head",
        children=[
            html.H2(id="title"),
            html.Div(className="grow"),
            html.Span(id="count", className="save-state", role="status", children="No unsaved changes"),
            html.Button("Discard", id="discard", className="btn", disabled=True),
            html.Button("Save", id="save", className="btn btn-primary", disabled=True),
        ],
    )


def action_bar() -> html.Div:
    return html.Div(
        id="action-bar",
        className="action-bar",
        children=[
            html.Div(
                id="browse-actions",
                style={"display": "contents"},
                children=[
                    html.Button("+ Add row", id="add", className="btn btn-primary"),
                    import_preview.import_button(),
                    *import_preview.download_buttons(),
                    html.Div(className="grow"),
                    dcc.Checklist(
                        id="showdel",
                        className="showdel",
                        options=[{"label": " Show deleted rows", "value": "y"}],
                        value=[],
                    ),
                ],
            ),
            html.Div(
                id="selection-actions",
                style={"display": "none"},
                children=[
                    html.B(id="selected-count"),
                    html.Button("Delete", id="delete", className="btn btn-danger", disabled=True),
                    html.Button("History", id="history", className="btn", disabled=True),
                    html.Button("Clear", id="clear", className="btn"),
                ],
            ),
        ],
    )


def grid() -> html.Div:
    return html.Div(
        className="grid-wrap",
        children=[
            dag.AgGrid(
                id="grid",
                rowData=[],
                columnDefs=[],
                dashGridOptions=GRID_OPTIONS,
                defaultColDef={"resizable": True, "sortable": True, "filter": True, "tooltipShowDelay": 300},
                columnSize="autoSize",
                columnSizeOptions={"skipHeader": False},
                className="ag-theme-quartz",
                style={"height": "calc(100vh - 190px)", "width": "100%"},
            ),
        ],
    )


def workbench(tables: dict[str, Table], names: list[str], email: str | None) -> html.Div:
    return html.Div(
        className="va",
        children=[
            dcc.Store(id="orig", data={}),
            dcc.Store(id="edits", data={}),
            dcc.Store(id="reload", data=0),
            dcc.Store(id="visible", data=names),
            dcc.Location(id="url"),
            html.Div(id="beforeunload", style={"display": "none"}),
            sidebar(tables, names, email),
            html.Main(
                className="va-main",
                children=[
                    page_head(),
                    action_bar(),
                    grid(),
                    html.Div(id="msg", className="muted", role="status", style={"marginTop": "6px"}),
                    html.Div(id="status", role="status"),
                    history_drawer.drawer(),
                    import_preview.dialog(),
                ],
            ),
        ],
    )
