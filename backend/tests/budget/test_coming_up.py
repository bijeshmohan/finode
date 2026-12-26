"""What is coming up: the entries dated ahead, soonest first; the budget is as of today."""

from datetime import date

import pytest

from finode.services.budget.budget import BudgetError
from tests.books import leg, post_account
from tests.svc import envelopes, month, plain, services, signed_in

FAKE_TODAY = date(2999, 11, 2)


@pytest.fixture
def accounts(client, root_accounts):
    bank = post_account(client, {"name": "Bank", "parent_id": root_accounts["Assets"], "balance": "10000"}).json()
    rent = post_account(client, {"name": "Rent", "parent_id": root_accounts["Expenses"]}).json()
    return {"bank": bank["id"], "rent": rent["id"], "expenses": root_accounts["Expenses"]}


def entry(client, accounts, on, payee="Shop", amount="100", **extra):
    body = {
        "date": str(on),
        "payee": payee,
        "postings": [
            leg({"id": accounts["expenses"]}, "debit", amount, category_id=accounts["rent"]),
            leg({"id": accounts["bank"]}, "credit", amount),
        ],
        **extra,
    }
    response = client.post("/api/transactions/", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def coming_up(client):
    """What is coming up (services/budget/coming_up.py), as the Coming up screen and the to-do bell read it."""
    from finode.services.budget.coming_up import ComingUpService

    session, user = signed_in(client)
    s = services(session, user)
    return ComingUpService(s.accounts, s.transactions)


def coming(client, through=None):
    return plain(coming_up(client).view(date.fromisoformat(through) if through else None))


@pytest.fixture
def fake_today(monkeypatch):
    """A day far ahead, so nothing real is due: the entries here are all dated after it."""
    monkeypatch.setattr("finode.services.budget.coming_up.local_today", lambda: FAKE_TODAY)
    monkeypatch.setattr("finode.services.budget.budget.local_today", lambda: FAKE_TODAY)
    return FAKE_TODAY


def test_entries_dated_ahead_are_listed_soonest_first(client, accounts, fake_today):
    entry(client, accounts, "2999-11-14", payee="Landlord Two", amount="30")
    entry(client, accounts, "2999-11-10", payee="Landlord", amount="1500")
    entry(client, accounts, "2999-11-03", payee="Cab", amount="70")
    found = coming(client, through="2999-11-30")
    assert [(i["date"], i["payee"], i["amount"]) for i in found["items"]] == [
        ("2999-11-03", "Cab", "70.00"),
        ("2999-11-10", "Landlord", "1500.00"),
        ("2999-11-14", "Landlord Two", "30.00"),
    ]
    assert all(i["transaction_id"] for i in found["items"]), "each opens its entry"
    assert found["count"] == 3 and found["total"] == "1600.00"
    assert found["through"] == "2999-11-30"


def test_it_ends_at_the_end_of_this_month_unless_asked(client, accounts, fake_today):
    entry(client, accounts, "2999-11-20", payee="This month")
    entry(client, accounts, "2999-12-05", payee="Next month")
    assert [i["payee"] for i in coming(client)["items"]] == ["This month"]
    assert coming(client)["through"] == "2999-11-30"
    assert [i["payee"] for i in coming(client, through="2999-12-31")["items"]] == ["This month", "Next month"]


def test_money_in_is_marked_and_a_mixed_list_has_no_total(client, accounts, root_accounts, fake_today):
    salary = client.post("/api/categories/", json={"name": "Pay", "kind": "income", "icon": "tag"}).json()
    paid = client.post(
        "/api/transactions/",
        json={
            "date": "2999-11-04",
            "payee": "Employer",
            "postings": [
                leg({"id": accounts["bank"]}, "debit", "900"),
                leg({"id": root_accounts["Income"]}, "credit", "900", category_id=salary["id"]),
            ],
        },
    )
    assert paid.status_code == 201, paid.text
    only_in = coming(client)
    assert [(i["income"], i["amount"]) for i in only_in["items"]] == [(True, "900.00")] and only_in["total"] == "900.00"
    entry(client, accounts, "2999-11-06", amount="40")
    mixed = coming(client)
    assert [i["income"] for i in mixed["items"]] == [True, False] and mixed["total"] is None


def test_looking_more_than_a_year_ahead_is_refused(client, accounts, monkeypatch):
    monkeypatch.setattr("finode.services.budget.coming_up.local_today", lambda: date(2998, 1, 1))
    assert coming(client, through="2998-12-31")["through"] == "2998-12-31"
    with pytest.raises(BudgetError):
        coming(client, through="2999-01-05")


def test_nothing_coming_up_is_an_empty_list(client, accounts, fake_today):
    assert coming(client) == {"through": "2999-11-30", "count": 0, "total": None, "items": []}


def test_the_budget_is_as_of_today_and_a_later_month_counts_what_is_dated_in_the_one_before(
    client, accounts, root_accounts, fake_today
):
    entry(client, accounts, "2999-11-10", amount="100")
    assert month(client)["activity"] == "0.00", "nothing dated ahead is in this month's spending yet"
    assert envelopes(client, as_of=fake_today)["cash"] == "10000.00", "nor in the budget's money"
    assert envelopes(client, as_of="2999-12-31")["cash"] == "9900.00", "by December it has happened"


def test_the_list_counts_them_and_says_what_they_come_to(client, accounts, fake_today):
    entry(client, accounts, "2999-11-10", payee="Cab", amount="70")
    one = client.get("/api/views/coming-up", params={"through": "2999-11-30"}).json()
    assert one["count"] == 1
    entry(client, accounts, "2999-11-12", payee="Landlord", amount="1500")
    seen = client.get("/api/views/coming-up", params={"through": "2999-11-30"}).json()
    assert (seen["count"], seen["total"]) == (2, "1570.00"), "both going out"
    assert [r["title"] for d in seen["days"] for r in d["rows"]] == ["Cab", "Landlord"]
