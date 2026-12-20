"""Reports: the breakdown is by category (what the money was for, as the budget counts it); the summary has the books'
expenses and the budget's spending, the same money now that every payment is spending in a category."""

import pytest

from tests.books import leg
from tests.budget.test_budget import account
from tests.svc import report


def paid(client, bank, to, amount):
    response = client.post(
        "/api/transactions/", json={"postings": [leg(to, "debit", amount), leg(bank, "credit", amount)]}
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def books(client, root_accounts):
    bank = account(client, root_accounts, "Bank", "Assets", balance="100000")
    emi = account(client, root_accounts, "EMI", "Expenses")
    food = account(client, root_accounts, "Food", "Expenses")
    salary = account(client, root_accounts, "Salary", "Income")
    return {"bank": bank, "emi": emi, "food": food, "salary": salary}


def breakdown(client, **params):
    return report(client, "breakdown", params)


def test_the_breakdown_is_by_category(client, books):
    paid(client, books["bank"], books["emi"], "1000")  # an EMI is spending in its category
    paid(client, books["bank"], books["food"], "200")
    by_category = breakdown(client)
    assert by_category["total"] == "1200.00"
    assert [(l["account"], l["amount"]) for l in by_category["lines"]] == [("EMI", "1000.00"), ("Food", "200.00")]


def test_income_is_by_category_too(client, books):
    client.post(
        "/api/transactions/",
        json={
            "postings": [
                leg(books["bank"], "debit", "900"),
                leg(books["salary"], "credit", "900"),
            ]
        },
    )
    income = breakdown(client, kind="income")
    assert income["total"] == "900.00" and income["lines"][0]["account"] == "Salary"


def test_the_summary_has_the_books_expenses_and_the_budgets_spending(client, books):
    paid(client, books["bank"], books["emi"], "1000")
    paid(client, books["bank"], books["food"], "200")
    summary = report(client, "summary")
    assert (summary["expenses"], summary["spent"], summary["net_income"]) == ("1200.00", "1200.00", "-1200.00")


def test_a_category_page_lists_the_payments_made_for_it(client, books):
    paid(client, books["bank"], books["emi"], "1000")
    entries = client.get(f"/api/categories/{books['emi']['id']}/register").json()
    assert [e["change"] for e in entries] == ["1000.00"] and entries[0]["counter_accounts"][0] == "Bank"


def test_a_category_named_on_a_line_to_a_budget_account_is_not_kept(client, books):
    """A category is an account (2026-12-19): only a line on Expenses or Income can be on one."""
    response = client.post(
        "/api/transactions/",
        json={
            "postings": [
                leg(books["food"], "debit", "5"),
                {
                    "account_id": books["bank"]["id"],
                    "side": "credit",
                    "amount": "5",
                    "category_id": books["food"]["id"],
                },
            ]
        },
    )
    assert response.status_code == 201, response.text
    bank_line = next(p for p in response.json()["postings"] if p["account_id"] == books["bank"]["id"])
    assert bank_line["category_id"] is None
