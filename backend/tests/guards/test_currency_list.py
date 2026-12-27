"""The currencies: the server's list (finode/currencies.py) and the one the phones offer without it
(shared/currencies.json) are the same."""

import json
from dataclasses import asdict

from finode.currencies import CURRENCIES
from tests.paths import SHARED


def test_the_phones_offer_the_servers_currencies():
    phones = json.loads((SHARED / "currencies.json").read_text())
    assert phones == [asdict(currency) for currency in CURRENCIES.values()]
