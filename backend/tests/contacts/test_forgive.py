"""Forgiving a debt: no money moves, the contact's account is cleared against Expenses (what they owed you, under a
spending category) or Income (what you owed them, under an earning one), oldest first and never beyond what is owed.
It crosses the budget's edge, so the budget sees it through the category; it can be reversed."""

import pytest

from tests.books import category, fill, new_envelope, post_account
from tests.svc import balanced, month, unallocated


@pytest.fixture
def bank(client, root_accounts):
    return post_account(client, {"name": "HDFC", "parent_id": root_accounts["Assets"], "balance": "10000"}).json()


@pytest.fixture
def alice(client):
    return client.post("/api/contacts/", json={"name": "Alice"}).json()


def send(client, contact, bank, direction="sent", purpose="loan", amount="500"):
    made = client.post(
        f"/api/contacts/{contact['id']}/transfers",
        json={"direction": direction, "purpose": purpose, "amount": amount, "account_id": bank["id"]},
    )
    assert made.status_code == 201, made.text
    return made.json()


def forgive(client, contact, category_id, direction="receivable", amount="200", **extra):
    return client.post(
        f"/api/contacts/{contact['id']}/forgive",
        json={"direction": direction, "amount": amount, "category_id": category_id, **extra},
    )


def balance(client, account_id):
    return float(client.get(f"/api/accounts/{account_id}").json()["balance"])


def budget(client):
    found = month(client)
    return float(unallocated(client)), {l["name"]: float(l["activity"]) for l in found["lines"]}


def test_forgiving_what_they_owe_is_spending(client, bank, alice):
    gifts = category(client, "Gifts given")
    presents = new_envelope(client, "Presents")
    assert fill(client, presents["id"], "10").status_code == 201  # envelopes in use
    send(client, alice, bank, amount="300")
    send(client, alice, bank, amount="200")
    ready, _ = budget(client)
    made = forgive(client, alice, gifts["id"], amount="400", description="Birthday")
    assert made.status_code == 201, made.text
    body = made.json()
    assert (body["purpose"], body["direction"], float(body["amount"]), body["description"]) == (
        "forgiven",
        "sent",
        400.0,
        "Birthday",
    )
    assert balance(client, alice["receivable_account_id"]) == 100 and balance(client, bank["id"]) == 9500
    waiting = client.get("/api/views/to-sort").json()
    assert waiting["count"] == 1 and float(waiting["envelope_total"]) == 400, "it left the budget: it waits to be filed"
    filed = client.put(
        f"/api/envelopes/entries/{body['transaction_id']}",
        json={"parts": [{"envelope_id": presents["id"], "amount": "400"}]},
    )
    assert filed.status_code == 200, filed.text
    after, lines = budget(client)
    assert lines["Presents"] == 400, "spent from the envelope it was filed in"
    assert after == ready, "what Alice owed was already in the budget: it is spent, not unallocated again"
    owed = client.get(f"/api/contacts/{alice['id']}/obligations", params={"include_settled": True}).json()
    assert sorted(float(o["outstanding_amount"]) for o in owed) == [0, 100], "the oldest is cleared first"
    entry = client.get(f"/api/views/contacts/{alice['id']}/entries/{body['transaction_id']}").json()
    assert entry["title"] == "Forgiven" and entry["can_reverse"]
    assert balanced(client)


def test_being_let_off_is_earning(client, bank, alice):
    gifts = category(client, "Gifts received", kind="income")
    send(client, alice, bank, direction="received", purpose="borrowing", amount="500")
    ready, _ = budget(client)
    made = forgive(client, alice, gifts["id"], direction="payable", amount="500")
    assert made.status_code == 201, made.text
    assert made.json()["direction"] == "received"
    assert balance(client, alice["payable_account_id"]) == 0 and balance(client, bank["id"]) == 10500
    after, _ = budget(client)
    assert after == ready + 500, "what you no longer owe is unallocated money"
    entry = client.get(f"/api/views/contacts/{alice['id']}/entries/{made.json()['transaction_id']}").json()
    assert entry["title"] == "Let off"


def test_forgiving_is_refused_beyond_what_is_owed(client, bank, alice):
    gifts = category(client, "Gifts given")
    earned = category(client, "Gifts received", kind="income")
    nothing = forgive(client, alice, gifts["id"])
    assert nothing.status_code == 400 and "nothing is owed" in nothing.json()["detail"]
    send(client, alice, bank, amount="100")
    more = forgive(client, alice, gifts["id"], amount="150")
    assert more.status_code == 400 and "only 100" in more.json()["detail"]
    wrong = forgive(client, alice, earned["id"], amount="50")
    assert wrong.status_code == 400 and "income category" in wrong.json()["detail"]
    assert forgive(client, alice, None, amount="10").status_code in (200, 201), "no category: it waits on the root"
    assert forgive(client, alice, gifts["id"], amount="0").status_code == 422
    assert balance(client, alice["receivable_account_id"]) == 90, "only the 10 let go without a category was saved"


def test_reversing_a_forgiven_debt_makes_it_owed_again(client, bank, alice):
    gifts = category(client, "Gifts given")
    send(client, alice, bank, amount="300")
    made = forgive(client, alice, gifts["id"], amount="300").json()
    assert balance(client, alice["receivable_account_id"]) == 0
    undone = client.post(f"/api/contacts/{alice['id']}/entries/{made['transaction_id']}/reverse")
    assert undone.status_code == 204, undone.text
    assert balance(client, alice["receivable_account_id"]) == 300
    owed = client.get(f"/api/contacts/{alice['id']}/obligations").json()
    assert [float(o["outstanding_amount"]) for o in owed] == [300]
    assert client.get(f"/api/transactions/{made['transaction_id']}").status_code == 404


def test_the_forgive_form_offers_what_is_owed_and_that_sides_categories(client, bank, alice):
    category(client, "Gifts given")
    category(client, "Gifts received", kind="income")
    empty = client.get(f"/api/views/contacts/{alice['id']}/forgive").json()
    assert empty["direction"] is None and float(empty["owed"]) == 0 and empty["contact_name"] == "Alice"
    send(client, alice, bank, amount="250")
    view = client.get(f"/api/views/contacts/{alice['id']}/forgive").json()
    assert view["direction"] == "receivable" and float(view["owed"]) == 250
    assert [g["title"] for g in view["categories"]] == ["Expenses"]
    assert "Gifts given" in {o["label"] for o in view["categories"][0]["options"]}
    send(client, alice, bank, direction="received", purpose="borrowing", amount="400")
    view = client.get(f"/api/views/contacts/{alice['id']}/forgive").json()
    assert view["direction"] == "payable" and float(view["owed"]) == 150, "evened out: you owe Alice 150"
    assert [g["title"] for g in view["categories"]] == ["Income"]
    assert client.get("/api/views/contacts/00000000-0000-4000-8000-0000000000aa/forgive").status_code == 404
