"""An entry may be saved with no category (2026-12-13): it waits as Uncategorised and is filed later from Budgets
(services/categorise.py, `GET /api/views/to-categorise`, `POST /api/transactions/{transaction_id}/categorise`)."""

import pytest

from tests.books import category
from tests.svc import balanced


def _account(client, name, key, **extra):
    response = client.post("/api/accounts/", json={"name": name, "type": key, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def _row(choice, side, amount):
    return {"choice": choice, "side": side, "amount": amount, "category_id": None, "posted_on": None}


def _save(client, kind, payee, *rows):
    body = {"kind": kind, "date": "2026-01-10", "payee": payee, "comment": "", "tags": [], "rows": list(rows)}
    saved = client.post("/api/entries", json=body)
    assert saved.status_code == 201, saved.text
    return saved.json()["transaction_id"]


def _balanced(client):
    assert balanced(client)


@pytest.fixture
def books(client):
    return {
        "bank": _account(client, "HDFC", "assets.cash", balance="1000"),
        "home": _account(client, "Home loan", "liabilities.loan"),
        "food": category(client, "Food", icon="utensils"),
        "fuel": category(client, "Fuel"),
        "salary": category(client, "Salary", kind="income"),
    }


def test_an_expense_with_no_category_waits_and_is_filed_with_one_tap(client, books):
    bank, food = books["bank"]["id"], books["food"]["id"]
    _save(client, "expense", "Swiggy", _row(bank, "credit", "40"), _row(food, "debit", "40"))  # how Swiggy goes
    waiting = _save(client, "expense", "Swiggy", _row(bank, "credit", "30"), _row(None, "debit", "30"))
    _balanced(client)

    card = client.get("/api/views/envelopes").json()["to_categorise"]
    assert card == {"count": 1, "spent": "30.00", "earned": "0.00"}

    sheet = client.get("/api/views/to-categorise").json()
    assert [e["row"]["id"] for e in sheet["entries"]] == [waiting]
    entry = sheet["entries"][0]
    assert (entry["kind"], entry["suggested"]) == ("expense", [food])
    names = [c["name"] for c in sheet["categories"]]
    assert names[0] == "Food" and "Uncategorised" not in names, names

    filed = client.post(f"/api/transactions/{waiting}/categorise", json={"category_id": food})
    assert filed.status_code == 200, filed.text
    assert filed.json()["count"] == 0
    lines = client.get(f"/api/transactions/{waiting}").json()["postings"]
    assert [p["category_id"] for p in lines if p["side"] == "debit"] == [food]
    assert client.get("/api/views/to-categorise").json()["entries"] == []
    _balanced(client)


def test_income_with_no_category_waits_for_an_earning_one(client, books):
    waiting = _save(client, "income", "Acme", _row(None, "credit", "500"), _row(books["bank"]["id"], "debit", "500"))
    entry = client.get("/api/views/to-categorise").json()["entries"][0]
    assert (entry["row"]["id"], entry["kind"], entry["amount"]) == (waiting, "income", "500.00")
    wrong = client.post(f"/api/transactions/{waiting}/categorise", json={"category_id": books["food"]["id"]})
    assert wrong.status_code == 400 and "income" in wrong.text
    right = client.post(f"/api/transactions/{waiting}/categorise", json={"category_id": books["salary"]["id"]})
    assert right.status_code == 200, right.text


def test_filing_is_refused_for_built_in_closed_and_unknown(client, books):
    waiting = _save(client, "expense", "Shop", _row(books["bank"]["id"], "credit", "5"), _row(None, "debit", "5"))
    built_in = next(c for c in client.get("/api/categories/").json() if c["system_key"] == "uncategorised.expense")
    refused = client.post(f"/api/transactions/{waiting}/categorise", json={"category_id": built_in["id"]})
    assert refused.status_code == 400 and "built in" in refused.text
    client.post(f"/api/categories/{books['fuel']['id']}/close")
    closed = client.post(f"/api/transactions/{waiting}/categorise", json={"category_id": books["fuel"]["id"]})
    assert closed.status_code == 400 and "closed" in closed.text
    unknown = client.post(
        "/api/transactions/00000000-0000-0000-0000-000000000001/categorise", json={"category_id": books["food"]["id"]}
    )
    assert unknown.status_code == 404
    done = client.post(f"/api/transactions/{waiting}/categorise", json={"category_id": books["food"]["id"]})
    assert done.status_code == 200
    again = client.post(f"/api/transactions/{waiting}/categorise", json={"category_id": books["food"]["id"]})
    assert again.status_code == 400 and "nothing waiting" in again.text


def test_interest_on_a_loan_waits_to_be_categorised_like_any_expense(client, books):
    """A category is just where the money went (2026-12-19): loan interest left on the root waits, as any expense."""
    _save(client, "expense", "Bank", _row(books["home"]["id"], "credit", "750"), _row(None, "debit", "750"))
    assert client.get("/api/views/envelopes").json()["to_categorise"]["count"] == 1
