"""One currency for the whole ledger: INR until the person picks another, a label and not a conversion."""

from decimal import Decimal

import pytest

from finode import currencies
from finode.models.utils import normalize_amount
from tests.books import fill, leg, new_envelope, post_account
from tests.svc import envelopes, plain, report, services


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("100", "100.00"),
        ("100.00000000", "100.00"),
        ("0.5", "0.50"),
        ("0.01250000", "0.0125"),
        ("1234.567", "1234.567"),
        ("0E-8", "0.00"),
        ("-12.5", "-12.50"),
        ("1E+2", "100.00"),
    ],
)
def test_normalize_amount(raw, expected):
    assert format(normalize_amount(Decimal(raw)), "f") == expected


# ---- the list of currencies ------------------------------------------------------------------------------------------


def test_the_currencies_are_the_iso_list_with_their_decimals():
    assert currencies.DEFAULT_CURRENCY == "INR"
    assert len(currencies.CURRENCIES) > 150
    assert currencies.find("inr").symbol == "₹" and currencies.find(" usd ").decimals == 2
    assert currencies.find("JPY").decimals == 0 and currencies.find("KWD").decimals == 3
    assert currencies.find("BTC") is None and currencies.find("") is None and currencies.find(None) is None
    assert all(len(code) == 3 and c.code == code for code, c in currencies.CURRENCIES.items())


# ---- the person's currency -------------------------------------------------------------------------------------------


def test_a_new_contact_is_in_rupees(client, session):
    assert client.get("/api/profile/").json()["default_currency"] == "INR"
    assert services(session).reports.summary().currency == "INR"


def test_the_currency_can_be_changed_and_only_relabels(client, account, session):
    client.patch(f"/api/accounts/{account['id']}", json={"balance": "1500.50"})
    changed = client.patch("/api/profile/", json={"default_currency": "usd"})
    assert changed.status_code == 200 and changed.json()["default_currency"] == "USD"
    assert services(session).reports.summary().currency == "USD"
    assert envelopes(client)["currency"] == "USD"
    assert client.get(f"/api/accounts/{account['id']}").json()["balance"] == "1500.50", "nothing is converted"


def test_other_profile_edits_leave_the_currency_alone(client):
    client.patch("/api/profile/", json={"default_currency": "EUR"})
    client.patch("/api/profile/", json={"first_name": "Ada"})
    assert client.get("/api/profile/").json()["default_currency"] == "EUR"


@pytest.mark.parametrize("code", ["BTC", "INFY", "nope", "RS"])
def test_an_unknown_currency_is_refused(client, code):
    refused = client.patch("/api/profile/", json={"default_currency": code})
    assert refused.status_code == 400 and "unknown currency" in refused.json()["detail"]
    assert client.get("/api/profile/").json()["default_currency"] == "INR"


def test_an_empty_currency_is_refused(client):
    assert client.patch("/api/profile/", json={"default_currency": ""}).status_code in (400, 422)


def test_the_currency_is_changed_through_the_profile(client):
    assert client.get("/api/profile/").json()["default_currency"] == "INR"
    assert {c["code"] for c in client.get("/api/profile/currencies").json()} >= {"INR", "JPY", "EUR"}
    assert client.patch("/api/profile/", json={"default_currency": "EUR"}).status_code == 200
    assert client.get("/api/profile/").json()["default_currency"] == "EUR"
    bad = client.patch("/api/profile/", json={"default_currency": "BTC"})
    assert bad.status_code in (400, 422) and client.get("/api/profile/").json()["default_currency"] == "EUR"


# ---- how many decimals an amount may have ----------------------------------------------------------------------------


def post(client, a, b, amount):
    return client.post(
        "/api/transactions/",
        json={
            "postings": [
                leg(a, "debit", amount),
                leg(b, "credit", amount),
            ]
        },
    )


def test_rupees_have_two_decimals(client, account, expense_account):
    assert post(client, expense_account, account, "10.25").status_code == 201
    refused = post(client, expense_account, account, "10.255")
    assert refused.status_code == 400 and "INR amounts can have at most 2 decimal places" in refused.json()["detail"]


def test_yen_have_none_and_the_dinar_has_three(client, account, expense_account):
    client.patch("/api/profile/", json={"default_currency": "JPY"})
    refused = post(client, expense_account, account, "10.5")
    assert refused.status_code == 400 and "JPY amounts can have at most 0 decimal places" in refused.json()["detail"]
    assert post(client, expense_account, account, "10").status_code == 201
    client.patch("/api/profile/", json={"default_currency": "KWD"})
    assert post(client, expense_account, account, "10.125").status_code == 201


def test_opening_balances_follow_the_same_rule(client, root_accounts):
    refused = post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "1.234"})
    assert refused.status_code == 400 and "at most 2 decimal places" in refused.json()["detail"]
    client.patch("/api/profile/", json={"default_currency": "JPY"})
    assert (
        post_account(client, {"name": "Wallet", "parent_id": root_accounts["Assets"], "balance": "1500"}).status_code
        == 201
    )


def test_the_budget_follows_it_too(client, root_accounts, expense_account):
    post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "500"})
    refused = fill(client, new_envelope(client, "Food")["id"], "1.234")
    assert refused.status_code == 400 and "decimal places" in refused.json()["detail"]


# ---- what is gone ----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path", ["/api/commodities/", "/api/prices/", "/api/prices/rate", "/commodities", "/commodities/prices"]
)
def test_assets_and_prices_are_gone(client, path):
    assert client.get(path).status_code in (404, 405)
    assert client.post(path, json={}).status_code in (404, 405)


def test_the_api_has_no_commodities_values_or_currencies_per_record(client, account, expense_account, session):
    made = post(client, expense_account, account, "10").json()
    assert "currency" not in made and all("value" not in p for p in made["postings"])
    read = client.get(f"/api/accounts/{account['id']}").json()
    assert "commodity" not in read and "unpriced" not in read
    assert client.get(f"/api/accounts/{account['id']}/holding").status_code in (404, 405)
    summary = plain(services(session).reports.summary())
    assert "unpriced" not in summary
    trial = report(client, "trial-balance")
    assert "totals" not in trial and trial["currency"] == "INR"


def test_extra_fields_from_older_clients_are_ignored(client, root_accounts, account, expense_account):
    made = client.post(
        "/api/transactions/",
        json={
            "currency": "USD",
            "postings": [
                {"category_id": expense_account["id"], "side": "debit", "amount": "10", "value": "3"},
                {"account_id": account["id"], "side": "credit", "amount": "10", "value": "3"},
            ],
        },
    )
    assert made.status_code == 201
    created = post_account(client, {"name": "Old", "parent_id": root_accounts["Assets"], "commodity": "USD"})
    assert created.status_code == 201


def test_a_currency_withdrawn_from_iso_4217_stays_with_who_has_it_and_is_offered_to_nobody_else(client):
    def codes() -> list[str]:
        return [c["code"] for c in client.get("/api/profile/currencies").json()]

    assert "XCG" in codes()
    assert not {"ANG", "BGN"} & set(codes())
    assert client.patch("/api/profile/", json={"default_currency": "BGN"}).status_code == 200
    assert codes()[-1] == "BGN"
    assert "ANG" not in codes()
