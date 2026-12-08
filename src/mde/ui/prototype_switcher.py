"""
Prototype: Variant switcher for column styling UI.

This module injects a floating switcher component and hooks it to the grid's column definitions.
"""

from dash import callback, dcc, html, Input, Output, State
from urllib.parse import urlencode, parse_qs


def prototype_switcher() -> html.Div:
    """Floating prototype variant switcher UI."""
    return html.Div(
        className="prototype-switcher",
        children=[
            html.Button("←", id="proto-prev", n_clicks=0),
            html.Div(
                children=[
                    html.Div("Variant", className="variant-label"),
                    html.Div(id="proto-label", children="A: Icon badges"),
                ],
                style={"text-align": "center"}
            ),
            html.Button("→", id="proto-next", n_clicks=0),
        ],
    )


def get_current_variant(search: str) -> str:
    """Extract variant from URL search params, default to 'A'."""
    if not search or not search.startswith("?"):
        return "A"
    params = parse_qs(search[1:])
    return params.get("variant", ["A"])[0]


VARIANT_NAMES = {
    "A": "Icon badges + light background",
    "B": "Header color-coding",
    "C": "Border + accent lines",
}


def register_prototype_callbacks(app):
    """Register callbacks for the prototype switcher. Call once on app init."""
    
    @callback(
        Output("proto-label", "children"),
        Input("url", "search"),
    )
    def update_label(search: str):
        variant = get_current_variant(search)
        name = VARIANT_NAMES.get(variant, "Unknown")
        return [
            html.Div("Variant", className="variant-label"),
            html.Div(f"{variant}: {name}"),
        ]
    
    @callback(
        Output("url", "search"),
        Input("proto-prev", "n_clicks"),
        Input("proto-next", "n_clicks"),
        State("url", "search"),
        prevent_initial_call=True,
    )
    def cycle_variant(prev_clicks, next_clicks, search: str):
        variants = ["A", "B", "C"]
        current = get_current_variant(search)
        current_idx = variants.index(current)
        
        # Determine which button was clicked
        ctx_id = None
        if prev_clicks and next_clicks:
            # Both changed, use the larger click count
            if prev_clicks > next_clicks:
                ctx_id = "proto-prev"
            else:
                ctx_id = "proto-next"
        elif prev_clicks:
            ctx_id = "proto-prev"
        elif next_clicks:
            ctx_id = "proto-next"
        
        if ctx_id == "proto-prev":
            new_idx = (current_idx - 1) % len(variants)
        else:
            new_idx = (current_idx + 1) % len(variants)
        
        new_variant = variants[new_idx]
        return f"?variant={new_variant}"
