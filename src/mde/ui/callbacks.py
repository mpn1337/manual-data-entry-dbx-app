"""Dash callbacks. Business rules live in mde.edits / mde.state / mde.grid; data access in mde.repository."""

import uuid

import psycopg
from dash import ClientsideFunction, Dash, Input, Output, State, callback_context, dcc, html, no_update

from mde.config import Table
from mde.edits import by_column, clear_cell_error, describe_db_error, diff
from mde.grid import column_defs
from mde.importing import build_export, build_template
from mde.repository import fetch_history, fetch_rows, save_changes
from mde.state import action_bar_mode, changed_columns, save_state, selection_state, unsaved_summary
from mde.ui import history_drawer
from mde.ui.layout import table_options
from mde.ui.session import table_context


def _prepare(row: dict) -> dict:
    return {**row, "_key": str(row["id"]), "_new": False, "_dirty": False}


def _db_message(e: psycopg.Error) -> str:
    return describe_db_error(e.sqlstate, str(e).splitlines()[0] if str(e) else type(e).__name__)


def _is_dirty(table, orig, row) -> bool:
    return bool(diff(table, orig, {row["_key"]: row})) or (row["_key"] not in orig and not row.get("is_deleted"))


def register_callbacks(app: Dash, tables: dict[str, Table]) -> None:
    app.clientside_callback(
        ClientsideFunction("mde", "guardUnload"),
        Output("beforeunload", "children"),
        Input("count", "data-count"),
        prevent_initial_call=True,
    )
    app.clientside_callback(
        ClientsideFunction("mde", "openHistory"),
        Output("history-dialog", "title"),
        Input("history-panel", "children"),
        prevent_initial_call=True,
    )
    app.clientside_callback(
        ClientsideFunction("mde", "closeHistory"),
        Output("history-close", "title"),
        Input("history-close", "n_clicks"),
        prevent_initial_call=True,
    )

    @app.callback(
        Output("grid", "rowData"),
        Output("grid", "columnDefs"),
        Output("title", "children"),
        Output("msg", "children"),
        Output("orig", "data"),
        Output("edits", "data", allow_duplicate=True),
        Input("table", "value"),
        Input("showdel", "value"),
        Input("discard", "n_clicks"),
        Input("reload", "data"),
        Input("url", "search"),
        prevent_initial_call="initial_duplicate",
        allow_duplicate=True,
    )
    def load(name, showdel, _discard, _reload, search: str):
        ctx = table_context(tables, name)
        if ctx is None:
            return [], [], "", "No table selected or no access.", {}, {}
        token, email, table, role = ctx
        try:
            rows, lookups = fetch_rows(table, role, token, email, bool(showdel), tables)
        except psycopg.Error as e:
            return [], [], table.name, f"Could not load {table.name}: {_db_message(e)}", {}, {}
        rows = [_prepare(r) for r in rows]
        can_edit = role in table.access.edit
        
        return (
            rows,
            column_defs(table, lookups, can_edit),
            table.name,
            "",
            {r["_key"]: r for r in rows},
            {},
        )

    @app.callback(
        Output("edits", "data"),
        Output("grid", "rowTransaction"),
        Input("grid", "cellValueChanged"),
        Input("add", "n_clicks"),
        Input("delete", "n_clicks"),
        State("edits", "data"),
        State("orig", "data"),
        State("table", "value"),
        State("grid", "selectedRows"),
        prevent_initial_call=True,
    )
    def track(changed, _add, _delete, edits, orig, name, selected):
        table = tables.get(name)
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
            row = {
                "_key": "new-" + uuid.uuid4().hex,
                "_new": True,
                "id": None,
                "is_deleted": False,
                **{c.name: None for c in table.columns},
            }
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

    @app.callback(
        Output("delete", "disabled"),
        Output("history", "disabled"),
        Output("browse-actions", "style"),
        Output("selection-actions", "style"),
        Output("action-bar", "className"),
        Output("selected-count", "children"),
        Input("grid", "selectedRows"),
    )
    def update_selection(selected):
        n = len(selected or [])
        s = selection_state(n)
        selecting = action_bar_mode(n) == "selection"
        return (
            s["delete_disabled"],
            s["history_disabled"],
            {"display": "none"} if selecting else {"display": "contents"},
            {"display": "contents"} if selecting else {"display": "none"},
            "action-bar selection" if selecting else "action-bar",
            f"{n} selected",
        )

    @app.callback(Output("grid", "deselectAll"), Input("clear", "n_clicks"), prevent_initial_call=True)
    def clear_selection(_n):
        return True

    @app.callback(
        Output("count", "children"),
        Output("count", "data-count"),
        Output("save", "disabled"),
        Output("discard", "disabled"),
        Output("table", "options"),
        Output("count", "className"),
        Input("edits", "data"),
        State("orig", "data"),
        State("table", "value"),
        State("visible", "data"),
    )
    def summarize(edits, orig, name, visible):
        table = tables.get(name)
        n = 0
        if table is not None and edits:
            cs = diff(table, orig or {}, edits)
            n = len(cs.inserts) + len(cs.updates) + len(cs.deletes)
        options = table_options(tables, visible or [], name, n)
        text, class_name = unsaved_summary(n)
        s = save_state(n)
        return text, n, s["save_disabled"], s["discard_disabled"], options, class_name

    @app.callback(
        Output("status", "children"),
        Output("reload", "data"),
        Output("grid", "rowTransaction", allow_duplicate=True),
        Input("save", "n_clicks"),
        State("edits", "data"),
        State("orig", "data"),
        State("table", "value"),
        State("reload", "data"),
        running=[
            (Output("save", "disabled"), True, False),
            (Output("discard", "disabled"), True, False),
            (Output("save", "children"), "Saving…", "Save"),
        ],
        prevent_initial_call=True,
    )
    def save(_n, edits, orig, name, reload):
        ctx = table_context(tables, name)
        if ctx is None:
            return html.Div("No access.", className="notice err"), no_update, no_update
        token, email, table, role = ctx
        try:
            errors = save_changes(table, tables, role, token, email, orig or {}, edits or {})
        except psycopg.Error as e:
            return (
                html.Div(f"Nothing was saved. Your edits are kept. {_db_message(e)}", className="notice err"),
                no_update,
                no_update,
            )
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

    @app.callback(
        Output("download-file", "data"),
        Input("download-template", "n_clicks"),
        Input("download-export", "n_clicks"),
        State("table", "value"),
        prevent_initial_call=True,
    )
    def download(_template, _export, name):
        ctx = table_context(tables, name)
        if ctx is None:
            return no_update
        token, email, table, role = ctx
        if callback_context.triggered_id == "download-template":
            return dcc.send_bytes(build_template(table), f"{table.name}_template.xlsx")
        try:
            rows, _ = fetch_rows(table, role, token, email, False, tables)
        except psycopg.Error:
            return no_update
        return dcc.send_bytes(build_export(table, rows), f"{table.name}.xlsx")

    @app.callback(
        Output("history-panel", "children"),
        Input("history", "n_clicks"),
        State("table", "value"),
        State("grid", "selectedRows"),
        prevent_initial_call=True,
    )
    def show_history(_n, name, selected):
        ctx = table_context(tables, name)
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
        return history_drawer.timeline(lines)
