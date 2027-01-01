"""How amounts are written, in one case file (shared/examples/format_cases.json) the app's tests read too (frontend/src/lib):
the few sentences the server words itself (finode/formatting.py) write a number as the app does. The file's date
cases are the app's alone (lib/dates.ts)."""

import json
from decimal import Decimal

import pytest

from finode import formatting
from tests.paths import SHARED

CASES = json.loads((SHARED / "examples" / "format_cases.json").read_text())


@pytest.mark.parametrize(("value", "grouping", "expected"), CASES["money"])
def test_money(value: str, grouping: str, expected: str):
    assert formatting.money(Decimal(value), style=grouping) == expected


@pytest.mark.parametrize(("text", "code", "expected"), [case for case in CASES["amount"] if case[1]])
def test_with_currency(text: str, code: str, expected: str):
    assert formatting.with_currency(text, code) == expected
