from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook, load_workbook

from mde.config import parse_tables
from mde.importing import preview

(FX,) = parse_tables(
    [
        """
name: fx
access: {read: [r], edit: [e]}
columns:
  - {name: currency_code, type: text, nullable: false}
  - {name: year, type: integer, nullable: false}
  - {name: rate, type: numeric, nullable: false}
  - {name: comment, type: text}
business_key: [currency_code, year]
"""
    ]
)
CURRENT = {
    "1": {"id": 1, "currency_code": "EUR", "year": 2026, "rate": Decimal("7.5"), "comment": "old", "is_deleted": False},
    "2": {"id": 2, "currency_code": "USD", "year": 2026, "rate": Decimal("6.9"), "comment": None, "is_deleted": False},
}


def xlsx(*rows) -> bytes:
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(list(r))
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def run(*rows):
    return preview(FX, xlsx(*rows), CURRENT, {})


HEAD = ("currency_code", "year", "rate", "comment")


def test_unknown_key_is_new():
    p = run(HEAD, ("SEK", 2026, 10.5, "x"))
    assert [r["currency_code"] for r in p.new] == ["SEK"]
    assert p.changes.inserts[0][1] == {"currency_code": "SEK", "year": 2026, "rate": Decimal("10.5"), "comment": "x"}


def test_matching_key_with_different_value_is_changed_with_old_and_new():
    p = run(HEAD, ("EUR", 2026, 7.6, "old"))
    (c,) = p.changed
    assert c.changes == {"rate": (Decimal("7.5"), Decimal("7.6"))}
    assert p.changes.updates[0][:2] == ("1", 1)


def test_matching_key_with_same_values_is_unchanged():
    p = run(HEAD, ("EUR", 2026, 7.5, "old"))
    assert len(p.unchanged) == 1 and not p.changes


def test_blank_keeps_and_null_clears():
    p = run(HEAD, ("EUR", 2026, 7.5, None), ("USD", 2026, 6.9, "null"))
    assert [c.key for c in p.changed] == []  # EUR blank keeps "old"; USD comment already None
    p = run(HEAD, ("EUR", 2026, 7.5, " NULL "))
    assert p.changed[0].changes == {"comment": ("old", None)}


def test_omitted_optional_column_untouched_and_unknown_header_warned():
    p = run(("currency_code", "year", "rate", "bogus"), ("EUR", 2026, 7.5, "z"))
    assert p.unchanged and any("bogus" in w for w in p.warnings)


def test_excel_datetime_in_date_column_is_unchanged():
    from datetime import date, datetime

    (t,) = parse_tables(
        [
            "name: d\naccess: {read: [r], edit: [e]}\n"
            "columns:\n  - {name: k, type: text, nullable: false}\n  - {name: day, type: date}\n"
            "business_key: [k]\n"
        ]
    )
    cur = {"1": {"id": 1, "k": "a", "day": date(2026, 1, 1), "is_deleted": False}}
    assert preview(t, xlsx(("k", "day"), ("a", datetime(2026, 1, 1))), cur, {}).unchanged


def test_system_columns_are_warned_and_missing_key_column_is_rejected():
    import pytest

    assert any("'id'" in w for w in run(("id", *HEAD), (1, "EUR", 2026, 7.5, "old")).warnings)
    with pytest.raises(ValueError, match="Business Key"):
        run(("rate",), (1,))


def test_blank_business_key_does_not_crash_and_numeric_text_key_matches():
    p = run(HEAD, (None, 2026, 1, "x"), ("NULL", 2026, 1, "x"))
    assert not p.new and sum("Business Key is blank" in w for w in p.warnings) == 2
    (t,) = parse_tables(
        [
            "name: n\naccess: {read: [r], edit: [e]}\n"
            "columns:\n  - {name: k, type: text, nullable: false}\n  - {name: v, type: text}\n"
            "business_key: [k]\n"
        ]
    )
    cur = {"1": {"id": 1, "k": "1", "v": "a", "is_deleted": False}}
    assert preview(t, xlsx(("k", "v"), (1.0, "a")), cur, {}).unchanged


def test_keys_match_after_trim_and_exact_case():
    p = run(HEAD, (" EUR ", 2026, 7.5, "old"), ("eur", 2026, 1, "x"))
    assert len(p.unchanged) == 1 and [r["currency_code"] for r in p.new] == ["eur"]


def test_template_has_user_managed_headers_only():
    from mde.importing import build_template

    ws = load_workbook(BytesIO(build_template(FX))).worksheets[0]
    assert [c.value for c in ws[1]] == list(HEAD)
    assert ws.max_row == 1


def test_export_reimports_as_unchanged():
    from mde.importing import build_export

    data = build_export(FX, list(CURRENT.values()))
    p = preview(FX, data, CURRENT, {})
    assert len(p.unchanged) == 2 and not p.new and not p.changed and not p.warnings



def test_export_keeps_text_starting_with_equals_as_text():
    from mde.importing import build_export

    rows = [{**CURRENT["1"], "comment": "=1+2"}]
    cur = {"1": rows[0]}
    p = preview(FX, build_export(FX, rows), cur, {})
    assert len(p.unchanged) == 1 and not p.changed
