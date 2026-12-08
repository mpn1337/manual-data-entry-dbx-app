"""Composition root: build the Dash app, wire layout and callbacks, run the server."""

import os
from pathlib import Path

import dash
from dash import html
from flask import has_request_context

from mde.config import load_tables
from mde.ui.callbacks import register_callbacks
from mde.ui.layout import workbench
from mde.ui.session import identity, visible_tables
from mde.ui.prototype_switcher import register_prototype_callbacks


def create_app() -> dash.Dash:
    tables = {t.name: t for t in load_tables(Path(os.environ.get("MDE_TABLES", "tables")))}
    app = dash.Dash(
        __name__,
        title="Manual data entry v2",
        suppress_callback_exceptions=True,
        assets_folder=str(Path(__file__).parent / "assets"),
    )

    def layout():
        if not has_request_context():  # Dash builds the layout once at startup to validate it
            return html.Div()
        token, email = identity()
        if not token:
            return html.Div("Sign-in required: no user token was forwarded.")
        names = [t.name for t in visible_tables(tables, token)]
        return workbench(tables, names, email)

    app.index_string = app.index_string.replace("<html>", '<html lang="en">')
    app.layout = layout
    register_callbacks(app, tables)
    register_prototype_callbacks(app)
    return app


app = create_app()
server = app.server

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("DATABRICKS_APP_PORT", 8050)))
