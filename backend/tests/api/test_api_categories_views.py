"""/api/views/categories and /api/views/categories/{category_id}: what the finode app's Categories page and a category's
page show (a category's for a month), worked out by services/categories_view.py."""

from datetime import date, timedelta

import pytest

from tests.books import leg
from tests.budget.test_budget import account
from tests.guards.test_isolation import B_USER, signed_in_as
from tests.svc import services

THIS_MONTH = date.today().replace(day=1)
LAST_MONTH = (THIS_MONTH - timedelta(days=1)).replace(day=1)


@pytest.fixture
def books(client, root_accounts):
    bank = account(client, root_accounts, "Bank", "Assets", balance="10000")
    salary = account(client, root_accounts, "Salary", "Income")
    food = account(client, root_accounts, "Food", "Expenses")
    groceries = account(client, root_accounts, "Groceries", "Expenses")
    dining = account(client, root_accounts, "Dining", "Expenses")
    rent = account(client, root_accounts, "Rent", "Expenses")
    travel = account(client, root_accounts, "Travel", "Expenses")
    return {
        "bank": bank,
        "salary": salary,
        "food": food,
        "groceries": groceries,
        "dining": dining,
        "rent": rent,
        "travel": travel,
    }


def entry(client, debit, credit, amount, when):
    response = client.post(
        "/api/transactions/",
        json={"date": when.isoformat(), "postings": [leg(debit, "debit", amount), leg(credit, "credit", amount)]},
    )
    assert response.status_code == 201, response.text


def view(client, path="/api/views/categories", **params):
    response = client.get(path, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_categories_are_listed_by_name_with_their_note_and_no_figures(client, books):
    entry(client, books["rent"], books["bank"], "600", THIS_MONTH)
    note = {"details": "Flat in Indiranagar, paid on the 5th"}
    assert client.patch(f"/api/categories/{books['rent']['id']}", json=note).status_code == 200
    seen = view(client)
    assert seen["tab"] == "expense" and not {"month", "is_current", "grand"} & set(seen)
    assert [(r["name"], r["details"]) for r in seen["rows"]] == [
        ("Dining", None),
        ("Food", None),
        ("Groceries", None),
        ("Rent", "Flat in Indiranagar, paid on the 5th"),
        ("Travel", None),
    ]
    assert not {"total", "share"} & set(seen["rows"][0])
    assert {r["built_in"] for r in seen["rows"]} == {False}


def test_the_built_in_uncategorised_says_so(client, books, session):
    uncategorised = services(session).categories.uncategorised("spending")
    [row] = [r for r in view(client)["rows"] if r["id"] == str(uncategorised.id)]
    assert row["built_in"] is True, "it cannot be deleted: the sheet offers no Delete"


def test_the_earning_tab(client, books):
    seen = view(client, tab="income")
    assert seen["tab"] == "income" and [r["name"] for r in seen["rows"]] == ["Salary"]


def test_a_spending_categorys_page_carries_its_budget_for_the_month(client, books):
    groceries = books["groceries"]["id"]
    body = {"amount": "1000", "month": THIS_MONTH.isoformat()}
    assert client.put(f"/api/budget/categories/{groceries}", json=body).is_success
    entry(client, books["groceries"], books["bank"], "300", THIS_MONTH)
    page = view(client, f"/api/views/categories/{groceries}")
    assert page["total"] == "300.00"
    assert page["budget"] == {
        "assigned": "1000.00",
        "activity": "300.00",
        "available": "700.00",
        "overspent_last_month": "0.00",
        "of": "1000.00",
        "percent": 30,
        "over": False,
    }


def test_a_categorys_page_over_its_budget_and_with_none(client, books):
    dining = books["dining"]["id"]
    entry(client, books["dining"], books["bank"], "120", THIS_MONTH)
    budget = view(client, f"/api/views/categories/{dining}")["budget"]
    assert (budget["assigned"], budget["available"], budget["of"], budget["over"]) == ("0.00", "-120.00", "0.00", True)
    assert view(client, f"/api/views/categories/{books['travel']['id']}")["budget"]["of"] is None


def test_a_spending_categorys_page_can_be_a_later_month_an_earning_ones_cannot(client, books):
    later = (THIS_MONTH + timedelta(days=40)).replace(day=1)
    rent = books["rent"]["id"]
    assert client.put(f"/api/budget/categories/{rent}", json={"amount": "500", "month": later.isoformat()}).is_success
    page = view(client, f"/api/views/categories/{rent}", month=later.strftime("%Y-%m"))
    assert (page["month"], page["is_current"], page["entries"]) == (later.strftime("%Y-%m"), False, [])
    assert page["budget"]["assigned"] == "500.00"
    salary = view(client, f"/api/views/categories/{books['salary']['id']}", month=later.strftime("%Y-%m"))
    assert salary["month"] == THIS_MONTH.strftime("%Y-%m") and salary["budget"] is None


def test_an_earning_categorys_page_has_its_month(client, books):
    entry(client, books["bank"], books["salary"], "5000", LAST_MONTH)
    page = view(client, f"/api/views/categories/{books['salary']['id']}", month=LAST_MONTH.strftime("%Y-%m"))
    assert (page["total"], page["is_current"], page["budget"]) == ("5000.00", False, None)


def test_a_closed_category_starts_no_entry(client, books):
    assert client.post(f"/api/categories/{books['travel']['id']}/delete").status_code == 200
    seen = client.get(f"/api/views/categories/{books['travel']['id']}")
    assert seen.status_code in (200, 404)
    rent = books["rent"]["id"]
    entry(client, books["rent"], books["bank"], "10", THIS_MONTH)
    assert client.post(f"/api/categories/{rent}/delete").status_code == 200
    assert view(client, f"/api/views/categories/{rent}")["new_transaction_url"] is None


def test_an_entry_on_a_category_page(client, books):
    entry(client, books["rent"], books["bank"], "600", THIS_MONTH)
    [row] = view(client, f"/api/views/categories/{books['rent']['id']}")["entries"]
    assert (row["amount"], row["inflow"], row["outflow"], row["balance"]) == ("600.00", False, True, None)


def test_a_bad_month_is_this_month_and_a_stranger_is_not_found(client, books):
    salary = f"/api/views/categories/{books['salary']['id']}"
    assert view(client, salary, month="13-2026")["month"] == THIS_MONTH.strftime("%Y-%m")
    assert view(client, salary, month="2999-01")["is_current"] is True, "never the future"
    with signed_in_as(B_USER):
        assert client.get(f"/api/views/categories/{books['rent']['id']}").status_code == 404
        assert "Rent" not in client.get("/api/views/categories").text


def form(client, **params):
    return view(client, "/api/views/category-form", **params)


def test_a_category_form(client, books):
    blank = form(client)
    assert (blank["editing"], blank["kind"]) == (False, "spending") and "groups" not in blank
    assert form(client, root="income")["kind"] == "earning"
    food = form(client, category_id=books["food"]["id"])
    assert food["editing"] is True and food["name"] == "Food" and "parent_id" not in food


def test_the_category_form_starts_on_the_icon(client, books, session):
    assert form(client)["icon"] is None, "a new category has no icon until one is chosen"
    food = form(client, category_id=books["food"]["id"])
    assert food["icon"] == "tag" and food["icon_fixed"] is False
    uncategorised = services(session).categories.uncategorised("spending")
    fixed = form(client, category_id=str(uncategorised.id))
    assert fixed["icon"] == "circle-dashed" and fixed["icon_fixed"] is True


def test_a_strangers_category_form_is_not_found(client, books):
    with signed_in_as(B_USER):
        assert client.get("/api/views/category-form", params={"category_id": books["food"]["id"]}).status_code == 404


# Ported from test_categories.py (the old Categories pages), step 10.


def test_a_used_category_deleted_stays_in_its_month_leaves_the_pickers_and_comes_back(client, books):
    entry(client, books["groceries"], books["bank"], "300", LAST_MONTH.replace(day=3))
    assert client.post(f"/api/categories/{books['groceries']['id']}/delete").status_code == 200
    assert "Groceries" not in [r["name"] for r in view(client)["rows"]], "a deleted category is not listed"
    last = view(client, f"/api/views/categories/{books['groceries']['id']}", month=LAST_MONTH.strftime("%Y-%m"))
    assert last["total"] == "300.00", "its page still has the month it was used"
    offered = {o["id"] for g in view(client, "/api/views/entry-form")["groups"] for o in g["options"]}
    assert books["groceries"]["id"] not in offered, "the Add screen does not offer it"
    assert client.post(f"/api/categories/{books['groceries']['id']}/reopen").status_code == 200
    assert books["groceries"]["id"] in {
        o["id"] for g in view(client, "/api/views/entry-form")["groups"] for o in g["options"]
    }


def test_a_category_has_no_account_page_and_an_account_no_category_page(client, books):
    assert client.get(f"/api/views/accounts/{books['rent']['id']}").status_code == 404
    assert client.get(f"/api/views/categories/{books['bank']['id']}").status_code == 404


def test_a_category_that_was_spent_in_can_be_deleted_without_emptying_it_first(client, books):
    entry(client, books["rent"], books["bank"], "900", THIS_MONTH)
    assert client.post(f"/api/categories/{books['rent']['id']}/close").status_code == 200, "its balance is spending"
    assert client.post(f"/api/accounts/{books['bank']['id']}/close").status_code == 400, (
        "an account holding money is not"
    )


def test_on_a_category_page_spending_goes_out_and_a_refund_comes_in(client, books):
    entry(client, books["rent"], books["bank"], "600", THIS_MONTH)
    entry(client, books["bank"], books["rent"], "100", THIS_MONTH)
    rows = view(client, f"/api/views/categories/{books['rent']['id']}")["entries"]
    assert sorted((r["amount"], r["inflow"], r["outflow"]) for r in rows) == [
        ("100.00", True, False),
        ("600.00", False, True),
    ]
