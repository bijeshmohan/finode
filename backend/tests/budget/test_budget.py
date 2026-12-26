"""A month seen through the envelopes (services/budget/budget.py): what was put in and spent, what carries on, and what is left
in no envelope (Unallocated, services/budget/envelope.py). Money goes in by envelope fills (/api/envelopes/moves) and leaves by
an entry's envelope split; nothing resets on the 1st (classic envelopes, 2026-12-17; envelopes apart from categories,
2026-12-19)."""

from datetime import date, timedelta

import pytest

from tests.books import leg, new_envelope, post_account
from tests.svc import envelopes, month, report, unallocated

THIS_MONTH = date.today().replace(day=1)
LAST_MONTH = (THIS_MONTH - timedelta(days=1)).replace(day=1)


def account(client, root, name, parent, **extra):
    response = post_account(client, {"name": name, "parent_id": root[parent], **extra})
    assert response.status_code == 201, response.text
    return response.json()


def _roots(client):
    return {a["name"]: a["id"] for a in client.get("/api/accounts/").json() if a["parent_id"] is None}


def move(client, source, target, amount, on=None, category=None):
    """Money goes from the source to the target; `category` labels the target's line (a payment into a loan: EMI). An
    envelope as the target is spending (on Expenses) paid from it; as the source, a refund given back to it."""
    label = {"category_id": category["id"]} if category else {}
    envelope = target if target.get("envelope") else source if source.get("envelope") else None
    if envelope is not None:
        expenses = {"id": _roots(client)["Expenses"]}
        target = expenses if target is envelope else target
        source = expenses if source is envelope else source
    body = {
        "postings": [
            leg(target, "debit", amount, **label),
            leg(source, "credit", amount),
        ]
    }
    if envelope is not None:
        body["envelopes"] = [{"envelope_id": envelope["id"], "amount": amount}]
    if on:
        body["date"] = on
    response = client.post("/api/transactions/", json=body)
    assert response.status_code == 201, response.text


def budget(client, when=None):
    return month(client, when)


def assign(client, category, amount, month=None):
    """Fill an envelope from Unallocated (on the month's first day, or today), and read the month back."""
    body = {"to_envelope_id": category["id"], "amount": amount}
    if month:
        body["date"] = month.isoformat()
    response = client.post("/api/envelopes/moves", json=body)
    assert response.status_code == 201, response.text
    return budget(client, month)


def take(client, source, target, amount, month=None, allow_short=False):
    """Move money between two envelopes (or back to Unallocated: `target` None)."""
    body = {"from_envelope_id": source["id"], "to_envelope_id": target["id"] if target else None, "amount": amount}
    if month:
        body["date"] = month.isoformat()
    if allow_short:
        body["allow_short"] = True
    return client.post("/api/envelopes/moves", json=body)


def line(data, name):
    return next(l for l in data["lines"] if l["name"] == name)


@pytest.fixture
def setup(client, root_accounts):
    bank = account(client, root_accounts, "Bank", "Assets", balance="1000")
    salary = account(client, root_accounts, "Salary", "Income")
    food = new_envelope(client, "Food")
    rent = new_envelope(client, "Rent")
    return {"bank": bank, "salary": salary, "food": food, "rent": rent, "roots": root_accounts}


# ---- unallocated -----------------------------------------------------------------------------


def test_the_money_in_budget_accounts_is_unallocated(client, setup):
    assert unallocated(client) == "1000.00" and envelopes(client)["cash"] == "1000.00"
    assert {l["name"] for l in budget(client)["lines"]} == {"Food", "Rent"}


def test_income_raises_it_and_filling_lowers_it(client, setup):
    move(client, setup["salary"], setup["bank"], "500")
    assert unallocated(client) == "1500.00"
    data = assign(client, setup["food"], "300")
    assert unallocated(client) == "1200.00" and line(data, "Food")["assigned"] == "300.00"
    assert line(data, "Food")["available"] == "300.00"


def test_fills_add_up_and_a_take_back_returns_money(client, setup):
    assign(client, setup["food"], "300")
    assert line(assign(client, setup["food"], "100"), "Food")["assigned"] == "400.00"
    assert take(client, setup["food"], None, "400").status_code == 201
    data = budget(client)
    assert line(data, "Food")["assigned"] == "0.00" and unallocated(client) == "1000.00"


def test_spending_lowers_the_envelope_not_unallocated(client, setup):
    assign(client, setup["food"], "300")
    move(client, setup["bank"], setup["food"], "120")
    data = budget(client)
    food = line(data, "Food")
    assert food["activity"] == "120.00" and food["available"] == "180.00"
    assert unallocated(client) == "700.00", "1000 - 120 spent - 180 left in Food = 700... and Rent has nothing"


def test_a_refund_gives_money_back_to_the_envelope(client, setup):
    assign(client, setup["food"], "300")
    move(client, setup["bank"], setup["food"], "120")
    move(client, setup["food"], setup["bank"], "20")
    assert line(budget(client), "Food")["available"] == "200.00"


def test_spending_from_an_empty_envelope_makes_it_short(client, setup):
    assign(client, setup["food"], "10")
    move(client, setup["bank"], setup["rent"], "50")
    data = budget(client)
    assert line(data, "Rent")["available"] == "-50.00"
    assert unallocated(client) == "990.00", "cash fell by 50 and so did what is in the envelopes"


def test_transfers_between_budget_accounts_change_nothing(client, root_accounts, setup):
    other = account(client, root_accounts, "Savings", "Assets")
    move(client, setup["bank"], other, "400")
    assert unallocated(client) == "1000.00"


# ---- credit cards ----------------------------------------------------------------------------------


def test_a_card_in_the_budget_makes_purchases_count_and_payments_neutral(client, root_accounts, setup):
    card = account(client, root_accounts, "Card", "Liabilities", on_budget=True)
    assign(client, setup["food"], "300")
    move(client, card, setup["food"], "100")  # bought on the card
    assert line(budget(client), "Food")["available"] == "200.00"
    assert envelopes(client)["cash"] == "900.00", "the card's debt counts against the cash"
    assert unallocated(client) == "700.00"
    move(client, setup["bank"], card, "100")  # paid the card off
    assert envelopes(client)["cash"] == "900.00" and unallocated(client) == "700.00"


# ---- months ------------------------------------------------------------------------------------------


def test_what_is_left_carries_into_the_next_month(client, setup):
    assign(client, setup["food"], "300", LAST_MONTH)
    move(client, setup["bank"], setup["food"], "100", on=LAST_MONTH.replace(day=15).isoformat())
    last = budget(client, LAST_MONTH)
    assert line(last, "Food")["available"] == "200.00"
    this = budget(client, THIS_MONTH)
    food = line(this, "Food")
    assert food["assigned"] == "0.00" and food["activity"] == "0.00" and food["available"] == "200.00"
    assert unallocated(client) == "700.00"


def test_a_short_envelope_stays_short_the_next_month(client, setup):
    assign(client, setup["rent"], "10", LAST_MONTH)  # budgeting started last month
    move(client, setup["bank"], setup["rent"], "40", on=LAST_MONTH.replace(day=10).isoformat())
    this = budget(client, THIS_MONTH)
    rent = line(this, "Rent")
    assert rent["available"] == "-30.00", "no reset on the 1st"
    assert unallocated(client) == "990.00", "the 30 is still owed by Rent, not taken from what is unallocated"


def test_covering_a_short_envelope_brings_it_back(client, setup):
    assign(client, setup["rent"], "10", LAST_MONTH)
    move(client, setup["bank"], setup["rent"], "40", on=LAST_MONTH.replace(day=10).isoformat())
    data = assign(client, setup["rent"], "30", THIS_MONTH)
    assert line(data, "Rent")["available"] == "0.00" and unallocated(client) == "960.00"


def test_any_day_in_the_month_names_it(client, setup):
    assign(client, setup["food"], "50", THIS_MONTH)
    assert line(budget(client, THIS_MONTH.replace(day=17)), "Food")["assigned"] == "50.00"
    assert line(budget(client, THIS_MONTH), "Food")["assigned"] == "50.00"


# ---- moving money --------------------------------------------------------------------------------------


def test_money_moves_between_envelopes(client, setup):
    assign(client, setup["food"], "300")
    assert take(client, setup["food"], setup["rent"], "120").status_code == 201
    data = budget(client)
    assert line(data, "Food")["available"] == "180.00" and line(data, "Rent")["available"] == "120.00"
    assert unallocated(client) == "700.00", "moving does not change what is unallocated"


def test_moving_more_than_an_envelope_holds_asks_first(client, setup):
    assign(client, setup["food"], "100")
    refused = take(client, setup["food"], setup["rent"], "150")
    assert refused.status_code == 400 and "short" in refused.text
    assert take(client, setup["food"], setup["rent"], "150", allow_short=True).status_code == 201
    assert line(budget(client), "Food")["available"] == "-50.00"


# ---- guards ----------------------------------------------------------------------------------------------


def test_closing_an_envelope_gives_back_what_is_in_it(client, setup):
    assign(client, setup["rent"], "100")
    deleted = client.delete(f"/api/envelopes/{setup['rent']['id']}")
    assert deleted.status_code == 200 and deleted.json()["outcome"] == "closed", "it has history: closed, not deleted"
    data = budget(client)
    assert unallocated(client) == "1000.00" and "Rent" not in {l["name"] for l in data["lines"]}, "closed and empty"
    fresh = new_envelope(client, "Fun")
    gone = client.delete(f"/api/envelopes/{fresh['id']}")
    assert gone.json()["outcome"] == "deleted"


def test_the_budget_does_not_touch_the_ledger(client, setup):
    before = report(client, "trial-balance")
    assign(client, setup["food"], "300")
    assert report(client, "trial-balance") == before


def test_the_empty_budget(client, root_accounts):
    assert unallocated(client) == "0.00" and budget(client)["lines"] == []


def test_the_monthly_plan_routes_are_gone(client, setup):
    assert client.get("/api/budget/").status_code == 404
    assert client.put(f"/api/budget/categories/{setup['food']['id']}", json={"amount": "5"}).status_code in (404, 405)
    assert client.post("/api/budget/move", json={}).status_code in (404, 405)
    assert client.post("/api/budget/copy", json={}).status_code in (404, 405)
    assert (
        client.get("/api/views/budget").status_code == 404 and client.get("/api/views/budget-move").status_code == 404
    )


# ---- before budgeting started, and later months ---------------------------------------------------------


def test_history_before_the_first_fill_is_in_no_envelope_and_waits_for_nothing(client, setup):
    move(client, setup["bank"], {"id": setup["roots"]["Expenses"]}, "40", on=LAST_MONTH.replace(day=10).isoformat())
    assign(client, setup["rent"], "10", THIS_MONTH)
    data = budget(client, THIS_MONTH)
    assert line(data, "Food")["available"] == "0.00"
    assert unallocated(client) == "950.00", "cash 960, 10 in Rent: the past spending is in no envelope"
    assert envelopes(client)["to_file"] == 0, "spending before budgeting started is not asked to be filed"
    move(client, setup["bank"], {"id": setup["roots"]["Expenses"]}, "5")
    assert envelopes(client)["to_file"] == 1 and budget(client)["unfiled"] == "5.00"
