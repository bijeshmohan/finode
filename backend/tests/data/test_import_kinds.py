"""The ledger file and the account types: the export writes each account under its type with its kind as a label too
(`account Assets:Cash:HDFC  ; kind: Cash`), the import reads that path, an older flat path with a label
(`account Assets:HDFC  ; kind: Bank Account`) or an older type in the middle (`Assets:Bank Account:HDFC`), and refuses
a new account that says none of them: finode never picks a type. Older journals' subcategories are flattened by the
rules of services/data/flatten.py."""

import pytest

from tests.books import leg
from tests.svc import report


def _import(client, text, **params):
    return client.post("/api/import", files={"file": ("a.ledger", text.encode())}, params=params)


def _kinds(client):
    return {a["name"]: a["type"] for a in client.get("/api/accounts/").json() if a["type"]}


def test_the_export_writes_the_kind_as_a_label(client):
    made = client.post("/api/accounts/", json={"name": "HDFC", "type": "assets.cash", "balance": "100"})
    assert made.status_code == 201
    text = client.get("/api/export", params={"format": "ledger"}).text
    assert "account Assets:Cash:HDFC  ; kind: Cash" in text
    assert "account Assets:Cash\n" not in text, "finode's own parent is not written"
    assert "    Assets:Cash:HDFC" in text


def test_an_export_imports_again_for_someone_else(client):
    from tests.conftest import TEST_USER_ID
    from tests.data.test_backup import OTHER, as_user

    hdfc = client.post("/api/accounts/", json={"name": "HDFC", "type": "assets.cash", "balance": "100"}).json()
    amex = client.post("/api/accounts/", json={"name": "Amex", "type": "liabilities.cards"}).json()
    food = client.post("/api/categories/", json={"name": "Food", "kind": "expense", "icon": "tag"}).json()
    body = {"postings": [leg(food, "debit", "40"), leg(amex, "credit", "40")]}
    assert client.post("/api/transactions/", json=body).status_code == 201
    text = client.get("/api/export", params={"format": "ledger"}).text
    assert hdfc
    try:
        as_user(OTHER)
        done = _import(client, text)
        assert done.status_code == 200, done.text
        assert _kinds(client) == {"HDFC": "assets.cash", "Amex": "liabilities.cards"}
    finally:
        as_user(TEST_USER_ID)


@pytest.mark.parametrize("path", ["Assets:Contacts:Asha", "Assets:Cash:Contacts:Asha", "Assets:Cash:Contacts"])
def test_a_contacts_accounts_are_not_imported(client, path):
    text = f"2026-01-02 Asha\n    {path}  50.00\n    Equity:Opening Balances\n"
    done = _import(client, text)
    assert done.status_code == 400 and "come back only with the contact, by restoring a backup" in done.text


def test_old_paths_still_import(client):
    text = (
        "2026-01-01 Shop\n"
        "    Expenses:Food:Groceries  40\n"
        "    Assets:Bank Account:HDFC\n"
        "2026-01-02 Fuel\n"
        "    Expenses:Car:Fuel  10\n"
        "    Expenses:Car  5\n"
        "    Liabilities:Credit Cards:Amex\n"
    )
    done = _import(client, text)
    assert done.status_code == 200, done.text
    assert _kinds(client) == {"HDFC": "assets.cash", "Amex": "liabilities.cards"}
    names = {c["name"] for c in client.get("/api/categories/").json()}
    assert {"Groceries", "Fuel", "Car"} <= names, "subcategories are categories; Car had a line of its own"
    assert "Food" not in names, "a group with nothing of its own goes"


def test_a_label_gives_a_new_account_its_kind(client):
    text = (
        "account Assets:Paytm  ; kind: Prepaid Wallet\n"
        "account Liabilities:Amex\n"
        "    ; kind: Credit Card\n"
        "\n"
        "2026-01-01 Top up\n"
        "    Assets:Paytm  50\n"
        "    Liabilities:Amex\n"
    )
    done = _import(client, text)
    assert done.status_code == 200, done.text
    assert _kinds(client) == {"Paytm": "assets.cash", "Amex": "liabilities.cards"}


def test_a_new_untyped_account_refuses_the_import(client):
    text = "2026-01-01 x\n    Assets:HDFC  5\n    Equity:Opening Balances\n"
    refused = _import(client, text)
    assert refused.status_code == 400
    assert "'Assets:HDFC' has no type: add `; kind: Cash` (or Credit) to its `account` line" in refused.text
    assert _kinds(client) == {}, "nothing was written"


def test_a_kind_that_does_not_fit_the_root_is_refused(client):
    text = "account Assets:Amex  ; kind: Credit Card\n\n2026-01-01 x\n    Assets:Amex  5\n    Equity:Opening Balances\n"
    refused = _import(client, text)
    assert refused.status_code == 400 and "'Assets:Amex' cannot be a Credit" in refused.text


def test_a_type_label_is_read_too(client):
    text = "account Assets:Wallet  ; type: Cash\n\n2026-01-01 x\n    Assets:Wallet  5\n    Equity:Opening Balances\n"
    assert _import(client, text).status_code == 200
    assert _kinds(client) == {"Wallet": "assets.cash"}


def test_an_account_named_after_its_kind_survives_an_export_and_an_import(client):
    """An account called "Cash" of the type Cash: its path is Assets:Cash:Cash, never the type's parent or the root."""
    from tests.conftest import TEST_USER_ID
    from tests.data.test_backup import OTHER, as_user

    cash = client.post("/api/accounts/", json={"name": "Cash", "type": "assets.cash", "balance": "100"}).json()
    food = client.post("/api/categories/", json={"name": "Food", "kind": "expense", "icon": "tag"}).json()
    assert client.post("/api/transactions/", json={"postings": [leg(food, "debit", "40"), leg(cash, "credit", "40")]})
    text = client.get("/api/export", params={"format": "ledger"}).text
    try:
        as_user(OTHER)
        done = _import(client, text)
        assert done.status_code == 200, done.text
        accounts = client.get("/api/accounts/").json()
        assert {a["name"]: (a["type"], a["balance"]) for a in accounts if a["type"]} == {
            "Cash": ("assets.cash", "60.00")
        }
        lines = {line["account"] for line in report(client, "trial-balance")["lines"]}
        assert "Assets" not in lines and "Assets:Cash" not in lines and "Assets:Cash:Cash" in lines
    finally:
        as_user(TEST_USER_ID)


@pytest.mark.parametrize("kind", ["Assets:Bank Account", "Assets:Cash"])
def test_a_line_to_a_kind_itself_is_refused(client, kind):
    text = f"2026-01-01 x\n    {kind}  5\n    Equity:Opening Balances\n"
    refused = _import(client, text)
    assert refused.status_code == 400 and f"'{kind}' is a kind, not an account" in refused.text
