from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook, load_workbook

from mde.config import parse_tables
from mde.importing import fingerprint, preview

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
    assert any("'id'" in w for w in run(("id", *HEAD), (1, "EUR", 2026, 7.5, "old")).warnings)
    p = run(("rate",), (1,))
    assert p.blocked and "Business Key" in p.invalid[0].reason


def test_blank_business_key_does_not_crash_and_numeric_text_key_matches():
    p = run(HEAD, (None, 2026, 1, "x"), ("NULL", 2026, 1, "x"))
    assert not p.new and sum("Business Key is blank" in i.reason for i in p.invalid) == 2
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


def test_invalid_rows_block_whole_import_with_row_and_reason():
    p = run(HEAD, ("SEK", 2026, 10.5, "x"), ("NOK", "abc", 1, None), ("DKK", 2026, None, None))
    assert p.blocked
    assert [i.row for i in p.invalid] == [3, 4]
    assert "year" in p.invalid[0].reason and "rate" in p.invalid[1].reason
    assert not p.changes and not p.new


def test_duplicate_and_blank_business_keys_are_invalid():
    p = run(HEAD, ("SEK", 2026, 1, None), ("SEK", 2026, 2, None), (None, 2026, 1, None), ("NOK", "NULL", 1, None))
    assert [i.row for i in p.invalid] == [3, 4, 5]
    assert "Duplicate" in p.invalid[0].reason


def test_missing_key_column_and_bad_files_block():
    assert run(("currency_code", "rate"), ("EUR", 1)).blocked
    assert preview(FX, b"not a workbook", CURRENT, {}).blocked
    assert not preview(FX, xlsx(HEAD), CURRENT, {}).blocked


def test_unknown_header_warns_but_does_not_block():
    p = run((*HEAD, "extra"), ("SEK", 2026, 1, None, "z"))
    assert not p.blocked and p.warnings


def test_row_cap(monkeypatch):
    from mde import importing

    monkeypatch.setattr(importing, "MAX_ROWS", 1)
    assert run(HEAD, ("A", 1, 1, None), ("B", 1, 1, None)).blocked


def test_blank_cell_on_matched_row_keeps_current_value():
    p = run(HEAD, ("EUR", 2026, 7.6, None))
    assert not p.blocked and p.changed[0].values["comment"] == "old"


def test_soft_deleted_match_is_restored_and_updated_not_changed():
    current = {**CURRENT, "3": {"id": 3, "currency_code": "NOK", "year": 2026, "rate": Decimal("1"), "comment": None,
                                "is_deleted": True, "recorded_at": "t3"}}
    p = preview(FX, xlsx(HEAD, ("NOK", 2026, 2, None)), current, {})
    (r,) = p.restored
    assert r.id == 3 and r.changes == {"rate": (Decimal("1"), Decimal("2"))}
    assert p.changes.restores[0][:2] == ("3", 3) and not p.changed and not p.changes.updates


def test_soft_deleted_match_without_other_changes_is_still_restored():
    current = {"3": {"id": 3, "currency_code": "NOK", "year": 2026, "rate": Decimal("1"), "comment": None,
                     "is_deleted": True}}
    p = preview(FX, xlsx(HEAD, ("NOK", 2026, 1, None)), current, {})
    assert len(p.restored) == 1 and not p.unchanged


def test_preview_records_versions_of_rows_it_will_touch():
    current = {"1": {**CURRENT["1"], "recorded_at": "v1"}, "2": {**CURRENT["2"], "recorded_at": "v2"}}
    p = preview(FX, xlsx(HEAD, ("EUR", 2026, 9, "old"), ("USD", 2026, 6.9, None)), current, {})
    assert p.versions == {1: "v1"}


def test_stale_ids_flags_changed_and_vanished_rows():
    from mde.importing import stale_ids

    assert stale_ids({1: "a", 2: "b", 3: "c"}, {1: "a", 2: "x"}) == [2, 3]
    assert stale_ids({1: "a"}, {1: "a"}) == []


def test_fingerprint_changes_when_a_touched_row_changes():
    before = fingerprint(run(HEAD, ("EUR", 2026, 8, "old"), ("SEK", 2026, 1, "x")))
    same = fingerprint(run(HEAD, ("EUR", 2026, 8, "old"), ("SEK", 2026, 1, "x")))
    assert before == same
    assert before["new"] == 1 and before["changed"] == ["1"]
    other = preview(FX, xlsx(HEAD, ("EUR", 2026, 8, "old")), {"1": {**CURRENT["1"], "recorded_at": "later"}}, {})
    assert fingerprint(other)["versions"] != before["versions"]


def test_naive_excel_timestamp_matches_timezone_aware_current_value():
    from datetime import UTC, datetime

    (ev,) = parse_tables(
        [
            "name: ev\naccess: {read: [r], edit: [e]}\ncolumns:\n  - {name: code, type: text, nullable: false}\n"
            "  - {name: at, type: timestamp}\nbusiness_key: [code]\n"
        ]
    )
    cur = {"1": {"id": 1, "code": "A", "at": datetime(2026, 1, 2, 3, 4, tzinfo=UTC), "is_deleted": False}}
    p = preview(ev, xlsx(("code", "at"), ("A", datetime(2026, 1, 2, 3, 4))), cur, {})
    assert len(p.unchanged) == 1 and not p.changed


def _download(invalid):
    from openpyxl import load_workbook

    from mde.importing import invalid_rows_xlsx

    ws = load_workbook(BytesIO(invalid_rows_xlsx(invalid))).worksheets[0]
    return [list(r) for r in ws.iter_rows(values_only=True)]


def test_preview_records_business_key_on_invalid_rows():
    p = run(HEAD, ("EUR", 2026, "abc", None), ("SEK", 2026, 1, None), ("SEK", 2026, 2, None))
    assert [(i.row, i.key) for i in p.invalid] == [(2, "EUR \u00b7 2026"), (4, "SEK \u00b7 2026")]


def test_invalid_rows_xlsx_has_row_key_reason():
    from mde.importing import InvalidRow

    rows = _download([InvalidRow(2, "Bad rate", "EUR \u00b7 2026"), InvalidRow(0, "The file is empty")])
    assert rows == [["Row", "Key", "Reason"], [2, "EUR \u00b7 2026", "Bad rate"], [None, None, "The file is empty"]]


def test_invalid_rows_xlsx_keeps_formula_like_text_as_text():
    from mde.importing import InvalidRow

    rows = _download([InvalidRow(3, "=1+1", "=SUM(A1)")])
    assert rows[1] == [3, "=SUM(A1)", "=1+1"]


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
