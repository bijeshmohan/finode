"""A month seen through the envelopes (services/budget.py): Ready to assign, what was put in and spent, what carries on.
Money goes in by envelope fills (/api/envelopes/moves); nothing resets on the 1st (classic envelopes, 2026-12-17)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from tests.books import leg, post_account

THIS_MONTH = date.today().replace(day=1)
LAST_MONTH = (THIS_MONTH - timedelta(days=1)).replace(day=1)


def account(client, root, name, parent, **extra):
    response = post_account(client, {"name": name, "parent_id": root[parent], **extra})
    assert response.status_code == 201, response.text
    return response.json()


def move(client, source, target, amount, on=None, category=None):
    """Money goes from the source to the target; `category` labels the target's line (a payment into a loan: EMI)."""
    label = {"category_id": category["id"]} if category else {}
    body = {
        "postings": [
            leg(target, "debit", amount, **label),
            leg(source, "credit", amount),
        ]
    }
    if on:
        body["date"] = on
    response = client.post("/api/transactions/", json=body)
    assert response.status_code == 201, response.text


def budget(client, month=None):
    response = client.get("/api/budget/", params={"month": month.isoformat()} if month else {})
    assert response.status_code == 200, response.text
    return response.json()


def assign(client, category, amount, month=None):
    """Fill an envelope from Unallocated (on the month's first day, or today), and read the month back."""
    body = {"to_category_id": category["id"], "amount": amount}
    if month:
        body["date"] = month.isoformat()
    response = client.post("/api/envelopes/moves", json=body)
    assert response.status_code == 201, response.text
    return budget(client, month)


def take(client, source, target, amount, month=None, allow_short=False):
    """Move money between two envelopes (or back to Unallocated: `target` None)."""
    body = {"from_category_id": source["id"], "to_category_id": target["id"] if target else None, "amount": amount}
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
    food = account(client, root_accounts, "Food", "Expenses")
    rent = account(client, root_accounts, "Rent", "Expenses")
    return {"bank": bank, "salary": salary, "food": food, "rent": rent, "roots": root_accounts}


# ---- ready to assign -----------------------------------------------------------------------------


def test_the_money_in_budget_accounts_is_ready_to_assign(client, setup):
    data = budget(client)
    assert data["ready_to_assign"] == "1000.00" and data["cash"] == "1000.00"
    assert data["budget_accounts"] == ["Assets:Cash:Bank"] and data["currency"] == "INR"
    assert {l["name"] for l in data["lines"]} == {"Food", "Rent"}


def test_income_raises_it_and_filling_lowers_it(client, setup):
    move(client, setup["salary"], setup["bank"], "500")
    assert budget(client)["ready_to_assign"] == "1500.00"
    data = assign(client, setup["food"], "300")
    assert data["ready_to_assign"] == "1200.00" and line(data, "Food")["assigned"] == "300.00"
    assert line(data, "Food")["available"] == "300.00"


def test_fills_add_up_and_a_take_back_returns_money(client, setup):
    assign(client, setup["food"], "300")
    assert line(assign(client, setup["food"], "100"), "Food")["assigned"] == "400.00"
    assert take(client, setup["food"], None, "400").status_code == 201
    data = budget(client)
    assert line(data, "Food")["assigned"] == "0.00" and data["ready_to_assign"] == "1000.00"


def test_spending_lowers_the_envelope_not_ready_to_assign(client, setup):
    assign(client, setup["food"], "300")
    move(client, setup["bank"], setup["food"], "120")
    data = budget(client)
    food = line(data, "Food")
    assert food["activity"] == "120.00" and food["available"] == "180.00"
    assert data["ready_to_assign"] == "700.00", "1000 - 120 spent - 180 left in Food = 700... and Rent has nothing"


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
    assert data["ready_to_assign"] == "990.00", "cash fell by 50 and so did what is in the envelopes"


def test_transfers_between_budget_accounts_change_nothing(client, root_accounts, setup):
    other = account(client, root_accounts, "Savings", "Assets")
    move(client, setup["bank"], other, "400")
    assert budget(client)["ready_to_assign"] == "1000.00"


# ---- credit cards ----------------------------------------------------------------------------------


def test_a_card_in_the_budget_makes_purchases_count_and_payments_neutral(client, root_accounts, setup):
    card = account(client, root_accounts, "Card", "Liabilities", on_budget=True)
    assign(client, setup["food"], "300")
    move(client, card, setup["food"], "100")  # bought on the card
    data = budget(client)
    assert line(data, "Food")["available"] == "200.00"
    assert data["cash"] == "900.00", "the card's debt counts against the cash"
    assert data["ready_to_assign"] == "700.00"
    move(client, setup["bank"], card, "100")  # paid the card off
    data = budget(client)
    assert data["cash"] == "900.00" and data["ready_to_assign"] == "700.00"
    assert "Liabilities:Credit:Card" in data["budget_accounts"]


# ---- months ------------------------------------------------------------------------------------------


def test_what_is_left_carries_into_the_next_month(client, setup):
    assign(client, setup["food"], "300", LAST_MONTH)
    move(client, setup["bank"], setup["food"], "100", on=LAST_MONTH.replace(day=15).isoformat())
    last = budget(client, LAST_MONTH)
    assert line(last, "Food")["available"] == "200.00"
    this = budget(client, THIS_MONTH)
    food = line(this, "Food")
    assert food["assigned"] == "0.00" and food["activity"] == "0.00" and food["available"] == "200.00"
    assert this["ready_to_assign"] == "700.00"
    assert last["ready_to_assign"] == "-300.00", "last month the 1000 did not exist yet (it arrived today)"


def test_a_short_envelope_stays_short_the_next_month(client, setup):
    assign(client, setup["rent"], "10", LAST_MONTH)  # budgeting started last month
    move(client, setup["bank"], setup["rent"], "40", on=LAST_MONTH.replace(day=10).isoformat())
    this = budget(client, THIS_MONTH)
    rent = line(this, "Rent")
    assert rent["available"] == "-30.00" and rent["overspent_last_month"] == "0.00", "no reset on the 1st"
    assert this["overspent_last_month"] == "0.00"
    assert this["ready_to_assign"] == "990.00", "the 30 is still owed by Rent, not taken from what is unallocated"


def test_covering_a_short_envelope_brings_it_back(client, setup):
    assign(client, setup["rent"], "10", LAST_MONTH)
    move(client, setup["bank"], setup["rent"], "40", on=LAST_MONTH.replace(day=10).isoformat())
    data = assign(client, setup["rent"], "30", THIS_MONTH)
    assert line(data, "Rent")["available"] == "0.00" and data["ready_to_assign"] == "960.00"


def test_a_month_shows_the_state_at_its_end(client, setup):
    # The month's first day: never ahead of today, so the money has arrived whatever day the test runs.
    move(client, setup["salary"], setup["bank"], "500", on=THIS_MONTH.isoformat())
    assert budget(client, LAST_MONTH)["ready_to_assign"] == "0.00", "the opening balance arrived this month"
    assert budget(client, THIS_MONTH)["ready_to_assign"] == "1500.00"


def test_any_day_in_the_month_names_it(client, setup):
    assign(client, setup["food"], "50", THIS_MONTH)
    assert budget(client, THIS_MONTH.replace(day=17))["month"] == THIS_MONTH.isoformat()
    assert line(budget(client, THIS_MONTH), "Food")["assigned"] == "50.00"


# ---- moving money --------------------------------------------------------------------------------------


def test_money_moves_between_envelopes(client, setup):
    assign(client, setup["food"], "300")
    assert take(client, setup["food"], setup["rent"], "120").status_code == 201
    data = budget(client)
    assert line(data, "Food")["available"] == "180.00" and line(data, "Rent")["available"] == "120.00"
    assert data["ready_to_assign"] == "700.00", "moving does not change what is left to assign"


def test_moving_more_than_an_envelope_holds_asks_first(client, setup):
    assign(client, setup["food"], "100")
    refused = take(client, setup["food"], setup["rent"], "150")
    assert refused.status_code == 400 and "short" in refused.text
    assert take(client, setup["food"], setup["rent"], "150", allow_short=True).status_code == 201
    assert line(budget(client), "Food")["available"] == "-50.00"


# ---- guards ----------------------------------------------------------------------------------------------


def test_deleting_a_category_removes_its_fills(client, setup):
    assign(client, setup["rent"], "100")
    assert client.post(f"/api/categories/{setup['rent']['id']}/delete").status_code == 200
    data = budget(client)
    assert data["ready_to_assign"] == "1000.00" and {l["name"] for l in data["lines"]} == {"Food"}


def test_the_budget_does_not_touch_the_ledger(client, setup):
    before = client.get("/api/reports/trial-balance").json()
    assign(client, setup["food"], "300")
    assert client.get("/api/reports/trial-balance").json() == before


def test_the_empty_budget(client, root_accounts):
    data = budget(client)
    assert data["ready_to_assign"] == "0.00" and data["lines"] == [] and data["budget_accounts"] == []


def test_the_monthly_plan_routes_are_gone(client, setup):
    assert client.put(f"/api/budget/categories/{setup['food']['id']}", json={"amount": "5"}).status_code in (404, 405)
    assert client.post("/api/budget/move", json={}).status_code in (404, 405)
    assert client.post("/api/budget/copy", json={}).status_code in (404, 405)
    assert (
        client.get("/api/views/budget").status_code == 404 and client.get("/api/views/budget-move").status_code == 404
    )


# ---- before budgeting started, and later months ---------------------------------------------------------


def test_history_before_the_first_fill_is_in_no_envelope(client, setup):
    move(client, setup["bank"], setup["food"], "40", on=LAST_MONTH.replace(day=10).isoformat())
    assign(client, setup["rent"], "10", THIS_MONTH)
    data = budget(client, THIS_MONTH)
    assert line(data, "Food")["available"] == "0.00" and data["overspent_last_month"] == "0.00"
    assert data["ready_to_assign"] == "950.00", "cash 960, 10 in Rent: the past spending is in no envelope"


NEXT_MONTH = (THIS_MONTH + timedelta(days=32)).replace(day=1)


def test_money_put_in_a_later_month_is_out_of_ready_to_assign_now(client, setup):
    before = budget(client)["ready_to_assign"]
    assign(client, setup["food"], "300", NEXT_MONTH)
    now = budget(client)
    assert Decimal(now["ready_to_assign"]) == Decimal(before) - 300
    assert now["assigned_to_later_months"] == "300.00" and line(now, "Food")["assigned"] == "0.00"
    nxt = budget(client, NEXT_MONTH)
    assert nxt["ready_to_assign"] == now["ready_to_assign"], "the same money, seen from the later month"
    assert line(nxt, "Food")["available"] == "300.00" and nxt["assigned_to_later_months"] == "0.00"


# ---- credit card payments ----------------------------------------------------------------------------------


@pytest.fixture
def card_books(client, root_accounts):
    bank = account(client, root_accounts, "Bank", "Assets", balance="1000")
    card = account(client, root_accounts, "Visa", "Liabilities", on_budget=True)
    food = account(client, root_accounts, "Food", "Expenses")
    return {"bank": bank, "card": card, "food": food}


def identity(data):
    """Ready to assign is always what is in the accounts, minus the card bills, minus the categories."""
    money, reserved, available, later = (
        Decimal(data[k]) for k in ("money_in_accounts", "reserved_for_cards", "available", "assigned_to_later_months")
    )
    assert Decimal(data["ready_to_assign"]) == money - reserved - available - later, data


def test_a_card_shows_what_is_set_aside_for_its_bill(client, card_books):
    assign(client, card_books["food"], "150")
    move(client, card_books["card"], card_books["food"], "100")  # a purchase on the card
    data = budget(client)
    [card] = data["cards"]
    assert card["path"] == "Liabilities:Credit:Visa" and card["owed"] == "100.00"
    assert card["charged"] == "100.00" and card["paid"] == "0.00"
    assert data["reserved_for_cards"] == "100.00" and data["money_in_accounts"] == "1000.00"
    assert line(data, "Food")["available"] == "50.00" and data["ready_to_assign"] == "850.00"
    identity(data)


def test_paying_the_card_releases_nothing_else(client, card_books):
    assign(client, card_books["food"], "150")
    move(client, card_books["card"], card_books["food"], "100")
    before = budget(client)["ready_to_assign"]
    move(client, card_books["bank"], card_books["card"], "100")  # the payment from the bank
    data = budget(client)
    [card] = data["cards"]
    assert card["owed"] == "0.00" and card["paid"] == "100.00" and card["charged"] == "100.00"
    assert data["ready_to_assign"] == before and data["reserved_for_cards"] == "0.00"
    assert data["money_in_accounts"] == "900.00"
    identity(data)


def test_a_card_in_credit_reserves_nothing(client, card_books):
    move(client, card_books["card"], card_books["food"], "100")
    move(client, card_books["bank"], card_books["card"], "150")  # paid too much
    data = budget(client)
    assert data["cards"][0]["owed"] == "0.00" and data["reserved_for_cards"] == "0.00"
    identity(data)


def test_the_breakdown_also_holds_with_money_assigned_to_later_months(client, card_books):
    assign(client, card_books["food"], "150")
    move(client, card_books["card"], card_books["food"], "100")
    assign(client, card_books["food"], "200", NEXT_MONTH)
    data = budget(client)
    assert data["assigned_to_later_months"] == "200.00" and data["reserved_for_cards"] == "100.00"
    identity(data)
    identity(budget(client, NEXT_MONTH))


def test_card_figures_follow_the_month(client, card_books):
    move(client, card_books["card"], card_books["food"], "40", on=LAST_MONTH.replace(day=5).isoformat())
    this = budget(client, THIS_MONTH)["cards"][0]
    last = budget(client, LAST_MONTH)["cards"][0]
    assert this["owed"] == "40.00" and this["charged"] == "0.00", "still owed, but charged last month"
    assert last["charged"] == "40.00" and last["owed"] == "40.00"
