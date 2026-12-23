"""An entry's envelope split (services/envelope_split.py): envelopes are apart from categories (the owner's rule,
2026-12-19), and money that leaves the budget's accounts is split across them by amount."""

import pytest

from tests.books import leg, new_envelope, split
from tests.budget.test_budget import account
from tests.svc import envelopes, report


@pytest.fixture
def books(client, root_accounts):
    bank = account(client, root_accounts, "Bank", "Assets", balance="1000")
    card = account(client, root_accounts, "Card", "Liabilities")
    fund = client.post("/api/accounts/", json={"name": "Fund", "type": "assets.investment"}).json()
    food = new_envelope(client, "Food")
    home = new_envelope(client, "Home")
    for envelope, amount in ((food, "500"), (home, "300")):
        made = client.post("/api/envelopes/moves", json={"to_envelope_id": envelope["id"], "amount": amount})
        assert made.status_code == 201, made.text
    groceries = client.post("/api/categories/", json={"name": "Food", "kind": "expense", "icon": "tag"}).json()
    return {
        "bank": bank,
        "card": card,
        "fund": fund,
        "food": food,
        "home": home,
        "groceries": groceries,
        "expenses": {"id": root_accounts["Expenses"]},
        "income": {"id": root_accounts["Income"]},
    }


def record(client, source, target, amount, parts=(), **extra):
    body = {"postings": [leg(target, "debit", amount), leg(source, "credit", amount)], **extra}
    if parts:
        body["envelopes"] = split(*parts)
    return client.post("/api/transactions/", json=body)


def balance(client, name):
    return next(e["balance"] for e in envelopes(client)["envelopes"] if e["name"] == name)


def test_spending_is_split_across_envelopes_by_amount(client, books):
    made = record(client, books["bank"], books["expenses"], "1000", [(books["food"], "700"), (books["home"], "300")])
    assert made.status_code == 201, made.text
    assert balance(client, "Food") == "-200.00" and balance(client, "Home") == "0.00"
    read = client.get(f"/api/envelopes/entries/{made.json()['id']}").json()
    assert (read["direction"], read["flow"], read["split"], read["left"]) == ("out", "1000.00", "1000.00", "0.00")
    assert [(p["name"], p["amount"]) for p in read["parts"]] == [("Food", "700.00"), ("Home", "300.00")]


def test_a_category_never_picks_an_envelope(client, books):
    """A category and an envelope with the same name are still two things."""
    made = record(client, books["bank"], books["groceries"], "100")
    assert made.status_code == 201, made.text
    assert balance(client, "Food") == "500.00"
    data = envelopes(client)
    assert (data["to_file"], data["to_file_total"]) == (1, "100.00") and data["unallocated"] == "100.00"


def test_the_split_is_never_more_than_what_left_the_budget(client, books):
    refused = record(client, books["bank"], books["expenses"], "100", [(books["food"], "70"), (books["home"], "40")])
    assert refused.status_code == 400 and "hold 110 but only 100 leaves" in refused.text
    inside = record(client, books["bank"], books["card"], "100", [(books["food"], "10")])
    assert inside.status_code == 400 and "no money into or out of the budget" in inside.text
    partly = record(client, books["bank"], books["expenses"], "100", [(books["food"], "60")])
    assert partly.status_code == 201
    assert envelopes(client)["to_file_total"] == "40.00", "the rest waits to be filed"


def test_a_sip_is_a_transfer_paid_from_an_envelope(client, books):
    made = record(client, books["bank"], books["fund"], "200", [(books["home"], "200")])
    assert made.status_code == 201, made.text
    assert balance(client, "Home") == "100.00" and envelopes(client)["to_file"] == 0


def test_card_spending_is_paid_from_envelopes_and_paying_the_card_is_not(client, books):
    assert record(client, books["card"], books["expenses"], "50", [(books["food"], "50")]).status_code == 201
    assert record(client, books["bank"], books["card"], "50").status_code == 201
    assert balance(client, "Food") == "450.00" and envelopes(client)["to_file"] == 0


def test_a_refund_lands_in_unallocated_unless_an_envelope_is_named(client, books):
    before = envelopes(client)["unallocated"]
    assert record(client, books["expenses"], books["bank"], "30").status_code == 201
    assert envelopes(client)["unallocated"] == f"{float(before) + 30:.2f}"
    assert record(client, books["expenses"], books["bank"], "20", [(books["food"], "20")]).status_code == 201
    assert balance(client, "Food") == "520.00"


def test_an_edit_keeps_the_split_while_it_fits(client, books):
    made = record(client, books["bank"], books["expenses"], "100", [(books["food"], "100")]).json()
    smaller = {"postings": [leg(books["expenses"], "debit", "80"), leg(books["bank"], "credit", "80")]}
    refused = client.patch(f"/api/transactions/{made['id']}", json=smaller)
    assert refused.status_code == 400 and "change the envelope split too" in refused.text
    fixed = client.patch(f"/api/transactions/{made['id']}", json={**smaller, "envelopes": split((books["food"], "80"))})
    assert fixed.status_code == 200, fixed.text
    assert balance(client, "Food") == "420.00"
    bigger = {"postings": [leg(books["expenses"], "debit", "90"), leg(books["bank"], "credit", "90")]}
    assert client.patch(f"/api/transactions/{made['id']}", json=bigger).status_code == 200
    assert balance(client, "Food") == "420.00" and envelopes(client)["to_file_total"] == "10.00"


def test_an_entry_that_stops_leaving_the_budget_drops_its_split(client, books):
    made = record(client, books["bank"], books["expenses"], "100", [(books["food"], "100")]).json()
    transfer = {"postings": [leg(books["card"], "debit", "100"), leg(books["bank"], "credit", "100")]}
    assert client.patch(f"/api/transactions/{made['id']}", json=transfer).status_code == 200
    assert balance(client, "Food") == "500.00"
    assert client.get(f"/api/envelopes/entries/{made['id']}").json()["direction"] == "none"


def test_deleting_an_entry_gives_its_envelopes_back(client, books):
    made = record(client, books["bank"], books["expenses"], "100", [(books["food"], "100")]).json()
    assert client.delete(f"/api/transactions/{made['id']}").status_code in (200, 204)
    assert balance(client, "Food") == "500.00"


def test_filing_an_entry_later(client, books):
    made = record(client, books["bank"], books["expenses"], "100").json()
    filed = client.put(f"/api/envelopes/entries/{made['id']}", json={"parts": split((books["home"], "100"))})
    assert filed.status_code == 200, filed.text
    assert balance(client, "Home") == "200.00" and envelopes(client)["to_file"] == 0
    cleared = client.put(f"/api/envelopes/entries/{made['id']}", json={"parts": []})
    assert cleared.json()["left"] == "100.00" and balance(client, "Home") == "300.00"


def test_a_closed_envelope_takes_no_new_part(client, books):
    assert client.post(f"/api/envelopes/{books['home']['id']}/close").status_code == 200
    refused = record(client, books["bank"], books["expenses"], "10", [(books["home"], "10")])
    assert refused.status_code == 400 and "closed" in refused.text


def test_the_split_changes_nothing_in_the_books(client, books):
    made = record(client, books["bank"], books["expenses"], "100").json()
    before = report(client, "trial-balance")
    client.put(f"/api/envelopes/entries/{made['id']}", json={"parts": split((books["food"], "100"))})
    assert report(client, "trial-balance") == before


def test_envelopes_are_named_once(client, books):
    assert client.post("/api/envelopes/", json={"name": "food"}).status_code == 400
    renamed = client.patch(f"/api/envelopes/{books['food']['id']}", json={"name": "Groceries"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "Groceries"


def test_opening_balances_come_out_of_unallocated_and_wait_for_nothing(client, books, root_accounts):
    """What a card already owed, or a balance put right, is not spending: Unallocated takes it (2026-12-23)."""
    before = envelopes(client)
    debt = account(client, root_accounts, "Old card", "Liabilities", balance="150")
    lowered = client.patch(f"/api/accounts/{books['bank']['id']}", json={"balance": "960"})
    assert lowered.status_code == 200, lowered.text
    after = envelopes(client)
    assert float(after["unallocated"]) == float(before["unallocated"]) - 190
    assert (after["to_file"], after["to_file_total"]) == (0, "0.00")
    assert client.get("/api/views/envelopes").json()["to_sort"] == 0
    assert client.get("/api/views/to-sort").json()["entries"] == []
    assert client.get("/api/views/to-file").json()["entries"] == []
    # Nor is it spending in the month; what is really spent from the same card still waits.
    assert record(client, debt, books["expenses"], "30").status_code == 201
    assert envelopes(client)["to_file_total"] == "30.00"
    assert client.get("/api/views/to-sort").json()["count"] == 1


def test_only_the_part_against_opening_balances_waits_for_nothing(client, books, root_accounts):
    account(client, root_accounts, "Old card", "Liabilities", balance="150")
    everything = client.get("/api/accounts/").json()
    opening = next(a for a in everything if a["name"] == "Opening Balances")
    made = client.post(
        "/api/transactions/",
        json={
            "postings": [
                leg(books["expenses"], "debit", "60"),
                leg(opening, "debit", "40"),
                leg(books["bank"], "credit", "100"),
            ],
            "envelopes": split((books["food"], "25")),
        },
    )
    assert made.status_code == 201, made.text
    assert envelopes(client)["to_file_total"] == "35.00"
