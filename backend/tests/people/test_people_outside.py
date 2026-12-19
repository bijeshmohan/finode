"""Money with a person kept outside the budget (2026-12-08): each person has an Outside account under Assets and under
Liabilities next to the Inside ones. A large loan to or from them stays out of Unallocated; money that crosses the
budget's edge (from or into a Cash or Credit account) carries a category, as with a Reserve or a Loan; evening out never
crosses the edge."""

import json

import pytest

from tests.books import category, fill, new_envelope
from tests.data.test_backup import OTHER, TEST_USER_ID, as_user
from tests.svc import balanced, month, report, unallocated


def _account(client, name, key, balance="0"):
    made = client.post("/api/accounts/", json={"name": name, "type": key, "balance": balance})
    assert made.status_code == 201, made.text
    return made.json()


@pytest.fixture
def books(client):
    return {
        "bank": _account(client, "HDFC", "assets.cash", "100000"),
        "fund": _account(client, "FD", "assets.investment", "500000"),
        "uncle": client.post("/api/contacts/", json={"name": "Uncle"}).json(),
        "lent": category(client, "Lent"),
        "repaid": category(client, "Repaid", kind="earning"),
        "borrowed": category(client, "Borrowed", kind="earning"),
        "gifts": category(client, "Gifts given"),
    }


def transfer(client, contact, account, direction="sent", amount="50000", **extra):
    purpose = "loan" if direction == "sent" else "borrowing"
    return client.post(
        f"/api/contacts/{contact['id']}/transfers",
        json={"direction": direction, "purpose": purpose, "amount": amount, "account_id": account["id"], **extra},
    )


def ready(client):
    return float(unallocated(client))


def balance(client, account_id):
    return float(client.get(f"/api/accounts/{account_id}").json()["balance"])


def person(client, contact):
    return client.get(f"/api/contacts/{contact['id']}").json()


def test_a_loan_from_a_cash_account_outside_the_budget_needs_a_category_and_leaves_the_budget(client, books):
    uncle, bank = books["uncle"], books["bank"]
    lending = new_envelope(client, "Lending")
    assert fill(client, lending["id"], "10").status_code == 201
    before = ready(client)
    refused = transfer(client, uncle, bank, outside=True)
    assert refused.status_code == 400 and "crosses the budget's edge" in refused.json()["detail"]
    made = transfer(client, uncle, bank, outside=True, category_id=books["lent"]["id"])
    assert made.status_code == 201, made.text
    assert made.json()["outside"] is True
    found = person(client, uncle)
    assert float(found["receivable_outside"]) == 50000 and float(found["receivable"]) == 0
    assert float(found["net"]) == 50000
    assert ready(client) == before - 50000, "the money left the budget and waits to be filed"
    filed = client.put(
        f"/api/envelopes/entries/{made.json()['id']}",
        json={"parts": [{"envelope_id": lending["id"], "amount": "50000"}]},
    )
    assert filed.status_code == 200, filed.text
    assert ready(client) == before, "filed in Lending, which goes short instead"
    lines = {line["name"]: float(line["activity"]) for line in month(client)["lines"]}
    assert lines["Lending"] == 50000
    assert balanced(client)


def test_a_loan_from_a_reserve_stays_outside_and_takes_no_category(client, books):
    uncle, fund = books["uncle"], books["fund"]
    before = ready(client)
    refused = transfer(client, uncle, fund, outside=True, category_id=books["lent"]["id"])
    assert refused.status_code == 400 and "takes no category" in refused.json()["detail"]
    assert transfer(client, uncle, fund, outside=True).status_code == 201
    assert ready(client) == before, "nothing crossed the budget's edge"
    assert float(person(client, uncle)["receivable_outside"]) == 50000
    assert balanced(client)


def test_inside_a_loan_takes_no_category_and_a_gift_is_never_outside(client, books):
    uncle, bank = books["uncle"], books["bank"]
    assert transfer(client, uncle, bank, category_id=books["lent"]["id"]).status_code == 400
    gift = client.post(
        f"/api/contacts/{uncle['id']}/transfers",
        json={"direction": "sent", "purpose": "gift", "amount": "10", "account_id": bank["id"], "outside": True},
    )
    assert gift.status_code == 400


def test_borrowing_outside_the_budget_brings_money_in_under_a_category(client, books):
    uncle, bank = books["uncle"], books["bank"]
    before = ready(client)
    made = transfer(client, uncle, bank, direction="received", amount="200000", outside=True,
                    category_id=books["borrowed"]["id"])  # fmt: skip
    assert made.status_code == 201, made.text
    assert float(person(client, uncle)["payable_outside"]) == 200000
    assert ready(client) == before + 200000
    assert balanced(client)


def test_settling_outside_pays_back_only_what_is_owed_outside(client, books):
    uncle, bank = books["uncle"], books["bank"]
    transfer(client, uncle, bank, amount="1000")  # inside: a small loan
    transfer(client, uncle, bank, amount="50000", outside=True, category_id=books["lent"]["id"])
    before = ready(client)
    paid = client.post(
        f"/api/contacts/{uncle['id']}/settlements",
        json={
            "direction": "received",
            "amount": "20000",
            "account_id": bank["id"],
            "outside": True,
            "category_id": books["repaid"]["id"],
        },
    )
    assert paid.status_code == 201, paid.text
    assert paid.json()["outside"] is True
    found = person(client, uncle)
    assert float(found["receivable_outside"]) == 30000 and float(found["receivable"]) == 1000
    assert ready(client) == before + 20000, "the money came back into the budget as Repaid"
    inside = client.post(
        f"/api/contacts/{uncle['id']}/settlements",
        json={
            "direction": "received",
            "amount": "1000",
            "account_id": bank["id"],
            "category_id": books["repaid"]["id"],
        },
    )
    assert inside.status_code == 400, "settling inside the budget takes no category"
    assert balanced(client)


def test_evening_out_never_crosses_the_budget_edge(client, books):
    uncle, bank = books["uncle"], books["bank"]
    transfer(client, uncle, bank, amount="50000", outside=True, category_id=books["lent"]["id"])
    transfer(client, uncle, bank, direction="received", amount="500")  # he paid your dinner: inside
    found = person(client, uncle)
    assert float(found["receivable_outside"]) == 50000 and float(found["payable"]) == 500
    assert float(found["net"]) == 49500
    # Inside alone, it evens out as before.
    transfer(client, uncle, bank, amount="200")
    found = person(client, uncle)
    assert float(found["payable"]) == 300 and float(found["receivable"]) == 0
    assert balanced(client)


def test_an_opening_balance_outside_does_not_reach_the_budget(client, books):
    uncle = books["uncle"]
    before = ready(client)
    made = client.post(
        f"/api/contacts/{uncle['id']}/opening-balance",
        json={"direction": "receivable", "amount": "300000", "outside": True},
    )
    assert made.status_code == 201, made.text
    assert float(person(client, uncle)["receivable_outside"]) == 300000
    assert ready(client) == before, "owed outside the budget: Unallocated does not move"
    net = report(client, "net-worth")
    assert any(float(line["amount"]) >= 300000 for line in net["lines"]), "net worth counts it"
    assert balanced(client)


def test_forgiving_outside_takes_no_category(client, books):
    uncle, fund = books["uncle"], books["fund"]
    transfer(client, uncle, fund, amount="10000", outside=True)
    with_category = client.post(
        f"/api/contacts/{uncle['id']}/forgive",
        json={"direction": "receivable", "amount": "1000", "category_id": books["gifts"]["id"], "outside": True},
    )
    assert with_category.status_code == 400
    before = ready(client)
    done = client.post(
        f"/api/contacts/{uncle['id']}/forgive",
        json={"direction": "receivable", "amount": "1000", "outside": True},
    )
    assert done.status_code == 201, done.text
    assert float(person(client, uncle)["receivable_outside"]) == 9000
    assert ready(client) == before
    assert balanced(client)


def test_archiving_waits_for_what_is_owed_outside(client, books):
    uncle, fund = books["uncle"], books["fund"]
    transfer(client, uncle, fund, amount="100", outside=True)
    refused = client.post(f"/api/contacts/{uncle['id']}/archive")
    assert refused.status_code == 400 and "outside the budget" in refused.json()["detail"]


def test_lending_outside_from_the_add_screen(client, books):
    uncle, bank = books["uncle"], books["bank"]
    saved = client.post(
        "/api/entries",
        json={
            "kind": "transfer",
            "outside": True,
            "rows": [
                {"choice": bank["id"], "side": "credit", "amount": "75000"},
                {"choice": uncle["id"], "side": "debit", "amount": "75000", "category_id": books["lent"]["id"]},
            ],
        },
    )
    assert saved.status_code in (200, 201), saved.text
    assert float(person(client, uncle)["receivable_outside"]) == 75000
    form = client.get("/api/views/entry-form", params={"transaction_id": saved.json()["transaction_id"]}).json()
    assert form["outside"] is True
    assert form["to_rows"][0]["choice"] == uncle["id"] and form["to_rows"][0]["category_id"] == books["lent"]["id"]
    settle = client.get("/api/views/entry-form", params={"move": "settle", "with": uncle["id"], "outside": True}).json()
    assert settle["outside"] is True and float(settle["total"]) == 75000
    assert balanced(client)


def test_a_backup_keeps_what_is_owed_outside(client, books):
    uncle, bank = books["uncle"], books["bank"]
    transfer(client, uncle, bank, amount="50000", outside=True, category_id=books["lent"]["id"])
    doc = client.get("/api/backup").json()
    assert any(o["outside"] for o in doc["obligations"])
    try:
        as_user(OTHER)
        done = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert done.status_code == 200, done.text
        found = client.get("/api/contacts/").json()[0]
        assert float(found["receivable_outside"]) == 50000 and float(found["receivable"]) == 0
        owed = client.get(f"/api/contacts/{found['id']}/obligations").json()
        assert [o["outside"] for o in owed] == [True]
        assert balanced(client)
    finally:
        as_user(TEST_USER_ID)
