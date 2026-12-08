"""Change History drawer: a right-hand top-layer panel showing one row's history as a timeline."""

from dash import html


def drawer() -> html.Dialog:
    return html.Dialog(
        id="history-dialog",
        className="hd",
        **{"aria-labelledby": "history-title"},
        children=[
            html.Header(
                [
                    html.H1("Change History", id="history-title"),
                    html.Button("Close", id="history-close", className="btn", type="button"),
                ],
                className="hd-head",
            ),
            html.Div(id="history-panel", className="hd-body"),
        ],
    )


def _op_class(op: str) -> str:
    return "op-" + op.lower().replace(" ", "-")


def _value(text: str, cls: str) -> html.Span:
    return html.Span(text, className=cls) if text else html.Span("empty", className="hp-empty")


def _change(ln: dict) -> html.Div:
    return html.Div(
        className="hp-change",
        children=[
            html.Span(ln["column"], className="hp-col"),
            _value(ln["old"], "hp-old"),
            html.Span("→", className="hp-arrow", **{"aria-label": "changed to"}),
            _value(ln["new"], "hp-new"),
        ],
    )


def timeline(lines: list[dict]) -> html.Ol:
    """One entry per recorded edit (`event`), newest first, each listing its changed columns."""
    events: dict[int, list[dict]] = {}
    for ln in lines:
        events.setdefault(ln["event"], []).append(ln)
    items = []
    for changes in events.values():
        first = changes[0]
        items.append(
            html.Li(
                [
                    html.Div(
                        [
                            html.Span(first["operation"], className=f"hp-badge {_op_class(first['operation'])}"),
                            html.Time(first["changed_at"]),
                            html.Span(first["changed_by"], className="muted"),
                        ],
                        className="hp-event-head",
                    ),
                    html.Div([_change(c) for c in changes]),
                ],
                className="hp-event",
            )
        )
    return html.Ol(items, className="hp-timeline")
