"""JSON request parsing: DRF's JSONParser plus a nesting limit (rules.md §9 input limits).

Python's json module handles deep nesting badly. A body nested about 16,000 levels parses,
but json.dumps raises RecursionError on it later; about 20,000 levels breaks json.loads
itself. RecursionError is not a ValueError, so DRF lets it through and the API answered 500.
Real payloads (template contexts) need a handful of levels, so anything deeper than
MAX_JSON_DEPTH is rejected up front with 400 validation_error.
"""

from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser

MAX_JSON_DEPTH = 32
TOO_DEEP_MESSAGE = f"JSON is nested deeper than {MAX_JSON_DEPTH} levels."


class SafeJSONParser(JSONParser):
    def parse(self, stream, media_type=None, parser_context=None):
        try:
            data = super().parse(stream, media_type, parser_context)
        except RecursionError as exc:
            raise ParseError(TOO_DEEP_MESSAGE) from exc
        if _deeper_than(data, MAX_JSON_DEPTH):
            raise ParseError(TOO_DEEP_MESSAGE)
        return data


def _deeper_than(data, limit: int) -> bool:
    """True if objects/arrays nest more than `limit` levels. Iterative: no recursion."""
    pending = [(data, 1)]
    while pending:
        item, depth = pending.pop()
        if isinstance(item, dict):
            children = item.values()
        elif isinstance(item, list):
            children = item
        else:
            continue
        if depth > limit:
            return True
        pending.extend((child, depth + 1) for child in children)
    return False
