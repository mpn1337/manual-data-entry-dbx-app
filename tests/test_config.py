from pathlib import Path

import pytest

from mde.config import ConfigError, load_tables, parse_tables

CURRENCY = """
name: currency
access: {read: [users], edit: [admins]}
columns:
  - {name: currency_code, type: text, nullable: false, ownership: user, regex: '^[A-Z]{3}$'}
  - {name: description, type: text, ownership: user}
business_key: [currency_code]
seed:
  - {currency_code: EUR, description: Euro}
"""

FX = """
name: fx_budget_rate
access: {read: [users], edit: [admins]}
columns:
  - {name: currency_code, type: text, nullable: false, ownership: user, lookup: currency}
  - {name: year, type: integer, nullable: false, ownership: user, min: 2000, max: 2100}
  - {name: rate, type: numeric, ownership: user}
business_key: [currency_code, year]
"""


def parse(*docs):
    return parse_tables(list(docs))


def test_valid_config_is_ordered_so_lookup_targets_come_first():
    tables = parse(FX, CURRENCY)
    assert [t.name for t in tables] == ["currency", "fx_budget_rate"]


def test_repository_example_tables_load():
    root = Path(__file__).parent.parent / "tables"
    names = [t.name for t in load_tables(root)]
    assert {"currency", "fx_budget_rate"} <= set(names)


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda s: s.replace("business_key: [currency_code]", "business_key: [nope]"), "business key column 'nope'"),
        (lambda s: s.replace("type: text, nullable: false", "type: blob, nullable: false"), "type"),
        (lambda s: s.replace("business_key: [currency_code]", "business_key: []"), "business_key"),
        (lambda s: s.replace("{name: description,", "{name: recorded_at,"), "reserved"),
        (lambda s: s.replace("regex: '^[A-Z]{3}$'", "regex: '('"), "regex"),
        (lambda s: s.replace("{currency_code: EUR, description: Euro}", "{currency_code: EUR, bogus: 1}"), "seed"),
        (lambda s: s.replace("edit: [admins]", "edit: []"), "edit"),
    ],
)
def test_invalid_table_fails_with_clear_message(mutate, message):
    with pytest.raises(ConfigError, match=message):
        parse(mutate(CURRENCY))


def test_lookup_to_unknown_table_fails():
    with pytest.raises(ConfigError, match="unknown table 'currency'"):
        parse(FX)


def test_seed_lookup_value_missing_from_target_seed_fails():
    fx = FX + "seed:\n  - {currency_code: SEK, year: 2027, rate: 1}\n"
    with pytest.raises(ConfigError, match="'currency_code' value 'SEK' is not seeded in 'currency'"):
        parse(CURRENCY, fx)


def test_seed_lookup_value_present_in_target_seed_passes():
    fx = FX + "seed:\n  - {currency_code: EUR, year: 2027, rate: 1}\n"
    assert [t.name for t in parse(CURRENCY, fx)] == ["currency", "fx_budget_rate"]


def test_lookup_to_composite_business_key_fails():
    pointer = """
name: pointer
access: {edit: [admins]}
columns:
  - {name: code, type: text, nullable: false, lookup: fx_budget_rate}
business_key: [code]
"""
    with pytest.raises(ConfigError, match="single-column business key"):
        parse(CURRENCY, FX, pointer)


def test_min_greater_than_max_fails():
    with pytest.raises(ConfigError, match="min"):
        parse(CURRENCY, FX.replace("min: 2000, max: 2100", "min: 5, max: 1"))


def test_seed_value_violating_rule_fails():
    with pytest.raises(ConfigError, match="regex"):
        parse(CURRENCY.replace("currency_code: EUR", "currency_code: eur"))


def test_duplicate_table_names_fail():
    with pytest.raises(ConfigError, match="duplicate"):
        parse(CURRENCY, CURRENCY)


def _doc(name="t", group="g"):
    return {
        "name": name,
        "access": {"read": [], "edit": [group]},
        "columns": [{"name": "k", "type": "text", "nullable": False}],
        "business_key": ["k"],
    }


@pytest.mark.parametrize("group", ["a$$; DROP", "a'b", 'a"b', "a$b"])
def test_group_names_with_quotes_or_dollars_are_rejected(group):
    with pytest.raises(ConfigError):
        parse_tables([_doc(group=group)])


def test_identifier_with_trailing_newline_is_rejected():
    with pytest.raises(ConfigError):
        parse_tables([_doc(name="t\n")])


def test_generated_constraint_names_over_63_chars_are_rejected():
    long_tbl = "t" * 30
    long_col = "c" * 40
    doc1 = f"name: {long_tbl}\naccess: {{read: [], edit: [g]}}\n"
    doc2 = "columns:\n  - {name: k, type: text, nullable: false}\n"
    doc3 = f"  - {{name: {long_col}, type: text, lookup: tgt}}\nbusiness_key: [k]\n"
    docs = [
        _doc(name="tgt"),
        doc1 + doc2 + doc3,
    ]
    with pytest.raises(ConfigError, match="63"):
        parse_tables(docs)


def test_table_description_is_optional():
    base = {
        "access": {"edit": ["e"]},
        "columns": [{"name": "k", "type": "text", "nullable": False}],
        "business_key": ["k"],
    }
    (with_desc,) = parse_tables([{**base, "name": "a", "description": "ISO currencies"}])
    (without,) = parse_tables([{**base, "name": "b"}])
    assert with_desc.description == "ISO currencies"
    assert without.description is None
