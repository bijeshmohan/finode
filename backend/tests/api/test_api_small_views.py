"""/api/views/todo and /api/views/coming-up: what the to-do bell's sheet and the Coming up list show in the finode app."""

from tests.books import leg, post_account
from tests.budget.test_coming_up import accounts, entry, fake_today  # noqa: F401  # fixtures
from tests.budget.test_todo_card_bills import card_with_bill
from tests.guards.test_isolation import B_USER, signed_in_as


def view(client, path, **params):
    response = client.get(path, params=params)
    assert response.status_code == 200, response.text
    return response.json()


# ---- the bell ---------------------------------------------------------------------------------------------------


def test_the_todo_view_counts_and_lists_what_needs_you(client, root_accounts, expense_account):
    visa = card_with_bill(client, root_accounts, expense_account, due_in=2)
    seen = view(client, "/api/views/todo")
    assert [(b["account_id"], b["name"], b["bill"], b["days_to_due"]) for b in seen["card_bills"]] == [
        (visa["id"], "Visa", "1250.00", 2)
    ]
    assert seen["count"] == client.get("/api/views/todo").json()["count"] == 1
    assert set(seen) == {"count", "card_bills", "next_bill"}, "no payments waiting for a category any more"
    assert seen["next_bill"] is None, "it already needs you"


def test_the_todo_view_names_the_next_bill(client, root_accounts, expense_account):
    visa = card_with_bill(client, root_accounts, expense_account, due_in=9)
    seen = view(client, "/api/views/todo")
    assert seen["count"] == 0 and seen["card_bills"] == []
    assert (seen["next_bill"]["account_id"], seen["next_bill"]["bill"], seen["next_bill"]["days_to_due"]) == (
        visa["id"],
        "1250.00",
        9,
    )


# ---- Coming up --------------------------------------------------------------------------------------------------


def test_coming_up_days(client, accounts, root_accounts, fake_today):
    salary = post_account(client, {"name": "Salary", "parent_id": root_accounts["Income"]}).json()["id"]
    entry(client, accounts, "2999-11-05", payee="Cab", amount="70")
    entry(client, accounts, "2999-11-05", payee="Lunch", amount="30")
    entry(client, accounts, "2999-11-07", payee="Cinema", amount="20")
    entry(client, accounts, "2999-11-09", payee="Landlord", amount="1500")
    entry(client, accounts, "2999-11-09", payee="Cab", amount="10")
    pay = {
        "date": "2999-11-12",
        "payee": "Work",
        "postings": [
            leg({"id": accounts["bank"]}, "debit", "500"),
            leg({"id": root_accounts["Income"]}, "credit", "500", category_id=salary),
        ],
    }
    assert client.post("/api/transactions/", json=pay).status_code == 201
    seen = view(client, "/api/views/coming-up", through="2999-11-30")
    assert seen["through"] == "2999-11-30" and seen["count"] == 6
    days = {d["date"]: d for d in seen["days"]}
    assert days["2999-11-05"]["total"] == "100.00", "two payments one way: the day adds up"
    assert days["2999-11-07"]["total"] is None, "one row: no total"
    assert days["2999-11-09"]["total"] == "1510.00", "two payments again"
    payday = days["2999-11-12"]["rows"][0]
    assert payday["income"] is True and payday["title"] == "Work"
    rows = days["2999-11-09"]["rows"]
    by_title = {r["title"]: r for r in rows}
    assert by_title["Landlord"]["transaction_id"] and by_title["Cab"]["transaction_id"]
    assert by_title["Cab"]["line"] == [], "the icon shows the category, the entry the account (2026-12-13)"


def test_a_mixed_day_has_no_total(client, accounts, root_accounts, fake_today):
    salary = post_account(client, {"name": "Salary", "parent_id": root_accounts["Income"]}).json()["id"]
    entry(client, accounts, "2999-11-05", payee="Cab", amount="70")
    pay = {
        "date": "2999-11-05",
        "payee": "Work",
        "postings": [
            leg({"id": accounts["bank"]}, "debit", "500"),
            leg({"id": root_accounts["Income"]}, "credit", "500", category_id=salary),
        ],
    }
    assert client.post("/api/transactions/", json=pay).status_code == 201
    (day,) = view(client, "/api/views/coming-up", through="2999-11-30")["days"]
    assert day["total"] is None and len(day["rows"]) == 2


def test_nothing_coming_up(client, accounts, fake_today):
    seen = view(client, "/api/views/coming-up")
    assert seen["count"] == 0 and seen["days"] == [] and seen["through"]


def test_strangers_see_none_of_it(client, accounts, fake_today):
    entry(client, accounts, "2999-11-09")
    with signed_in_as(B_USER):
        assert view(client, "/api/views/coming-up")["days"] == []
        assert view(client, "/api/views/todo")["count"] == 0
    assert view(client, "/api/views/coming-up")["count"] == 1


def test_coming_up_more_than_a_year_ahead_is_refused(client, accounts):
    too_far = client.get("/api/views/coming-up", params={"through": "2999-12-31"})
    assert too_far.status_code == 400 and "366 days ahead" in too_far.json()["detail"]
