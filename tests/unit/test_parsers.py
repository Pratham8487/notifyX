"""apps.core.parsers.SafeJSONParser: DRF's JSON parser plus a nesting limit."""

import io

import pytest
from rest_framework.exceptions import ParseError

from apps.core.parsers import MAX_JSON_DEPTH, SafeJSONParser


def parse(text: str):
    return SafeJSONParser().parse(io.BytesIO(text.encode()))


def nested_lists(depth: int) -> str:
    return "[" * depth + "]" * depth


def test_parses_normal_json():
    assert parse('{"a": [1, {"b": "c"}], "d": null}') == {"a": [1, {"b": "c"}], "d": None}


def test_the_limit_is_32_levels():
    assert MAX_JSON_DEPTH == 32


def test_nesting_up_to_the_limit_is_accepted():
    assert parse(nested_lists(32)) is not None


def test_one_level_deeper_is_rejected():
    with pytest.raises(ParseError, match="deeper than 32 levels"):
        parse(nested_lists(33))


def test_objects_count_as_levels():
    with pytest.raises(ParseError, match="deeper than 32 levels"):
        parse('{"a":' * 33 + "1" + "}" * 33)


def test_wide_but_shallow_json_is_fine():
    assert len(parse("[" + ",".join(["[1]"] * 5000) + "]")) == 5000


def test_nesting_too_deep_for_python_is_a_parse_error():
    """json.loads raises RecursionError (not ValueError) here; DRF alone would give a 500."""
    with pytest.raises(ParseError, match="deeper than 32 levels"):
        parse(nested_lists(100_000))


def test_invalid_json_is_still_a_parse_error():
    with pytest.raises(ParseError, match="JSON parse error"):
        parse("{")
