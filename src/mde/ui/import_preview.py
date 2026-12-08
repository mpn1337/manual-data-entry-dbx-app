"""Import dialog: upload control, Import Preview rendering (variant A), and the Apply button state."""

from typing import Any

from dash import dcc, html

from mde.config import Table
from mde.importing import ImportPreview

CATEGORIES = ("new", "changed", "restored", "unchanged", "invalid")
DASH = "\u2014"


def fmt(v: Any) -> str:
    return DASH if v is None else str(v)


def change_count(p: ImportPreview) -> int:
    return len(p.new) + len(p.changed) + len(p.restored)


def counts(p: ImportPreview) -> dict[str, int]:
    return {
        "new": len(p.new),
        "changed": len(p.changed),
        "restored": len(p.restored),
        "unchanged": len(p.unchanged),
        "invalid": len(p.invalid),
    }


def apply_label(p: ImportPreview) -> str:
    return f"Apply {change_count(p)} changes"


def apply_disabled(p: ImportPreview) -> bool:
    return p.blocked or change_count(p) == 0


def default_tab(p: ImportPreview) -> str:
    c = counts(p)
    return next((k for k in ("invalid", "changed", "new", "restored", "unchanged") if c[k]), "changed")


def _key(table: Table, row: dict) -> str:
    return " \u00b7 ".join(fmt(row.get(k)) for k in table.business_key)


def _chg(old: Any, new: Any) -> html.Span:
    return html.Span([html.Del(fmt(old)), " \u2192 ", html.Ins(fmt(new))], className="chg")


def _table(head: list[str], rows: list[list]) -> html.Table:
    return html.Table(
        [
            html.Thead(html.Tr([html.Th(h, scope="col") for h in head])),
            html.Tbody([html.Tr([html.Td(c) for c in r]) for r in rows]),
        ],
        className="imp-table",
    )


def _panels(table: Table, p: ImportPreview) -> dict[str, html.Table]:
    other = [c.name for c in table.columns if c.name not in table.business_key]
    head = ["Key", *other]

    def plain(r: dict) -> list:
        return [_key(table, r), *[fmt(r.get(c)) for c in other]]

    def diff_row(r: Any) -> list:
        return [_key(table, r.values), *[_chg(*r.changes[c]) if c in r.changes else DASH for c in other]]

    return {
        "new": _table(head, [plain(r) for r in p.new]),
        "changed": _table(head, [diff_row(r) for r in p.changed]),
        "restored": _table(head, [diff_row(r) for r in p.restored]),
        "unchanged": _table(head, [plain(r) for r in p.unchanged]),
        "invalid": html.Div(
            [
                html.Button("Download invalid rows (.xlsx)", id="import-download-invalid", className="btn"),
                _table(["Row", "Problem"], [[i.row or "File", i.reason] for i in p.invalid]),
            ]
        )
        if p.invalid
        else _table(["Row", "Problem"], []),
    }


def preview_view(table: Table, p: ImportPreview) -> html.Div:
    """Summary chips, optional banner, tabs per category and their panels."""
    c = counts(p)
    selected = default_tab(p)
    return html.Div(
        [
            html.Div(
                [html.Span([html.B(n), f" {k}"], className=f"chip c-{k}") for k, n in c.items()],
                className="chips",
            ),
            html.Div(
                "The import is blocked: fix the invalid rows in the file and upload it again. "
                "Nothing has been written.",
                className="banner",
                role="alert",
            )
            if p.blocked
            else None,
            html.Ul([html.Li(w) for w in p.warnings], className="warn-list") if p.warnings else None,
            html.Div(
                [
                    html.Button(
                        f"{k.capitalize()} ({c[k]})",
                        role="tab",
                        className="tab",
                        **{"aria-selected": str(k == selected).lower(), "data-imp-tab": k},
                    )
                    for k in CATEGORIES
                ],
                role="tablist",
                className="tabs",
            ),
            *[
                html.Div(
                    panel,
                    role="tabpanel",
                    hidden=(k != selected),
                    className="panel",
                    **{"data-imp-panel": k},
                )
                for k, panel in _panels(table, p).items()
            ],
        ]
    )


def excel_menu() -> html.Div:
    return html.Div(
        [
            html.Button(
                [
                    html.Img(src="assets/excel.svg", alt="", className="xl-icon"),
                    "Excel ",
                    html.Span("\u25be", **{"aria-hidden": "true"}),
                ],
                id="excel-menu-trigger",
                className="btn menu-trigger",
                type="button",
                **{"aria-haspopup": "menu", "data-menu-trigger": "excel-menu"},
            ),
            html.Div(
                [
                    html.Button(
                        "Import from Excel",
                        id="import-open",
                        className="menu-item item-import",
                        role="menuitem",
                        **{"data-imp": "open"},
                    ),
                    html.Button(
                        "Download template",
                        id="download-template",
                        className="menu-item item-template",
                        role="menuitem",
                    ),
                    html.Button(
                        "Export to Excel", id="download-export", className="menu-item item-export", role="menuitem"
                    ),
                    dcc.Download(id="download-file"),
                ],
                id="excel-menu",
                className="menu",
                **{"data-menu": "excel-menu", "role": "menu", "aria-labelledby": "excel-menu-trigger"},
            ),
        ],
        className="menu-wrap",
    )


def dialog() -> html.Dialog:
    return html.Dialog(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.H3("Review import", id="import-title"),
                            html.Div(className="grow"),
                            html.Button("\u2715", className="btn x", **{"data-imp": "close", "aria-label": "Close"}),
                        ],
                        className="imp-top",
                    ),
                    dcc.Upload(
                        id="import-upload",
                        children=html.Div(
                            ["Drop an .xlsx file here or ", html.Span("choose a file", className="link")],
                            className="upload-hint",
                        ),
                        accept=".xlsx",
                        multiple=False,
                        className="upload",
                    ),
                    html.Div(id="import-result", role="status", children=None),
                    html.Div(id="import-error", role="alert"),
                    dcc.Store(id="import-file"),
                    dcc.Store(id="import-done"),
                    dcc.Download(id="import-invalid-download"),
                ],
                className="imp-body",
            ),
            html.Div(
                [
                    html.Span(id="import-info", className="muted"),
                    html.Div(className="grow"),
                    html.Button("Cancel", className="btn", **{"data-imp": "close"}),
                    html.Button(
                        "Apply changes",
                        id="import-apply",
                        className="btn btn-primary confirm",
                        disabled=True,
                    ),
                ],
                className="imp-foot",
            ),
        ],
        id="import-dialog",
        className="imp-dialog",
        **{"aria-labelledby": "import-title"},
    )
