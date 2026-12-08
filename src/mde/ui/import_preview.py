# ruff: noqa: E501
"""Import Preview UI (design mock). Static sample data, no backend yet: confirming just closes the dialog."""

from dash import dcc, html

COLS = ["currency_code", "year"]

NEW = [
    (3, {"currency_code": "GBP", "year": "2027", "rate": "0.86", "comment": "—"}),
    (4, {"currency_code": "SEK", "year": "2027", "rate": "11.40", "comment": "New market"}),
]
CHANGED = [
    (5, {"currency_code": "USD", "year": "2027"}, {"rate": ("1.08", "1.10")}),
    (6, {"currency_code": "NOK", "year": "2027"}, {"rate": ("11.60", "11.90"), "comment": ("—", "Revised Q2")}),
]
RESTORED = [(7, {"currency_code": "CHF", "year": "2026"}, {"rate": ("0.95", "0.97")})]
UNCHANGED = [(2, {"currency_code": "EUR", "year": "2027", "rate": "1.00", "comment": "Base currency"})]
INVALID = [
    (9, {"currency_code": "DKK", "year": "2027"}, "rate: “abc” is not a number"),
    (11, {"currency_code": "XXX", "year": "2027"}, "currency_code: “XXX” is not in currency"),
]
COUNTS = {
    "new": len(NEW),
    "changed": len(CHANGED),
    "restored": len(RESTORED),
    "unchanged": len(UNCHANGED),
    "invalid": len(INVALID),
}


def _key(k: dict) -> str:
    return " · ".join(k[c] for c in COLS)


def _chg(old: str, new: str):
    return html.Span([html.Del(old), " → ", html.Ins(new)], className="chg")


def _table(head: list[str], rows: list[list]):
    return html.Table(
        [
            html.Thead(html.Tr([html.Th(h, scope="col") for h in head])),
            html.Tbody([html.Tr([html.Td(c) for c in r]) for r in rows]),
        ],
        className="imp-table",
    )


def _diff_cells(ch: dict):
    return [_chg(*ch["rate"]) if "rate" in ch else "—", _chg(*ch["comment"]) if "comment" in ch else "—"]


def _summary():
    return html.Div(
        [
            html.Span([html.B(COUNTS[k]), f" {k}"], className=f"chip c-{k}" + (" err-only" if k == "invalid" else ""))
            for k in COUNTS
        ],
        className="chips",
    )


def _panels():
    plain = [[n, _key(v), v["rate"], v["comment"]] for n, v in NEW]
    same = [[n, _key(v), v["rate"], v["comment"]] for n, v in UNCHANGED]
    return {
        "new": _table(["Row", "Key", "rate", "comment"], plain),
        "changed": _table(["Row", "Key", "rate", "comment"], [[n, _key(k), *_diff_cells(ch)] for n, k, ch in CHANGED]),
        "restored": _table(["Row", "Key", "rate", "comment"], [[n, _key(k), *_diff_cells(ch)] for n, k, ch in RESTORED]),
        "unchanged": _table(["Row", "Key", "rate", "comment"], same),
        "invalid": _table(["Row", "Key", "Problem"], [[n, _key(k), msg] for n, k, msg in INVALID]),
    }


def import_button():
    return html.Button(
        [html.Img(src="assets/excel.svg", alt="", className="xl-icon"), "Import from Excel"],
        id="import-open",
        className="btn",
        **{"data-imp": "open"},
    )


def download_buttons():
    return [
        html.Button("Download template", id="download-template", className="btn"),
        html.Button("Export to Excel", id="download-export", className="btn"),
        dcc.Download(id="download-file"),
    ]


def dialog():
    panels = _panels()
    tabs = html.Div(
        [
            html.Button(
                f"{name.capitalize()} ({COUNTS[name]})",
                role="tab",
                className="tab" + (" err-only" if name == "invalid" else ""),
                **{"aria-selected": "true" if name == "changed" else "false", "data-imp-tab": name},
            )
            for name in panels
        ],
        role="tablist",
        className="tabs",
    )
    return html.Dialog(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.H3("Review import"),
                            html.Div(className="grow"),
                            dcc.Checklist(
                                id="imp-errors",
                                options=[{"label": " Demo: simulate invalid rows", "value": "y"}],
                                value=[],
                                className="sim",
                            ),
                            html.Button("✕", className="btn x", **{"data-imp": "close", "aria-label": "Close"}),
                        ],
                        className="imp-top",
                    ),
                    _summary(),
                    html.Div(
                        "The import is blocked: fix the invalid rows in the file and upload it again. Nothing has been written.",
                        className="banner err-only",
                        role="alert",
                    ),
                    tabs,
                    *[
                        html.Div(
                            p,
                            role="tabpanel",
                            hidden=(name != "changed"),
                            className="panel" + (" err-only" if name == "invalid" else ""),
                            **{"data-imp-panel": name},
                        )
                        for name, p in panels.items()
                    ],
                ],
                className="imp-body",
            ),
            html.Div(
                [
                    html.Span("fx_budget_rate · fx_budget_rate_2027.xlsx · 8 rows read", className="muted"),
                    html.Div(className="grow"),
                    html.Button("Cancel", className="btn", **{"data-imp": "close"}),
                    html.Button("Apply 5 changes", className="btn btn-primary confirm", **{"data-imp": "close"}),
                ],
                className="imp-foot",
            ),
        ],
        id="import-dialog",
        className="imp-dialog",
        **{"aria-label": "Review import"},
    )
