"""Investment and Loan accounts sit outside the budget; Cash and Credit inside. Money that crosses the edge carries a
category on the outside line: a spending one going out (SIP, EMI), an earning one coming back (Redeemed, Borrowed).
An entry wholly inside or wholly outside needs none, and the budget never counts one wholly outside."""

import pytest

from tests.books import category, leg


def _account(client, name, key, **extra):
    response = client.post("/api/accounts/", json={"name": name, "type": key, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def _entry(client, *legs):
    return client.post("/api/transactions/", json={"postings": list(legs)})


def _budget(client):
    response = client.get("/api/budget/")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def books(client):
    return {
        "bank": _account(client, "HDFC", "assets.cash", balance="1000"),
        "fund": _account(client, "Index fund", "assets.investment"),
        "home": _account(client, "Home loan", "liabilities.loan"),
        "sip": category(client, "SIP"),
        "emi": category(client, "EMI"),
        "redeemed": category(client, "Redeemed", kind="earning"),
        "borrowed": category(client, "Borrowed", kind="earning"),
    }


def test_investment_and_loan_sit_under_their_own_parents(client, books):
    every = {a["id"]: a for a in client.get("/api/accounts/").json()}
    assert every[books["fund"]["parent_id"]]["name"] == "Investment"
    assert every[books["home"]["parent_id"]]["name"] == "Loan"
    assert _budget(client)["budget_accounts"] == ["Assets:Cash:HDFC"], "only Cash and Credit are in the budget"


def test_money_into_an_investment_needs_a_category(client, books):
    bare = _entry(client, leg(books["fund"], "debit", "100"), leg(books["bank"], "credit", "100"))
    assert bare.status_code == 400 and "crosses the budget's edge" in bare.text and "Index fund" in bare.text
    sip = {"category_id": books["sip"]["id"]}
    made = _entry(client, leg(books["fund"], "debit", "100", **sip), leg(books["bank"], "credit", "100"))
    assert made.status_code == 201, made.text


def test_a_sip_is_spending_in_its_category(client, books):
    sip = {"category_id": books["sip"]["id"]}
    _entry(client, leg(books["fund"], "debit", "100", **sip), leg(books["bank"], "credit", "100"))
    data = _budget(client)
    line = next(l for l in data["lines"] if l["name"] == "SIP")
    assert line["activity"] == "100.00" and data["cash"] == "900.00"


def test_money_out_of_an_investment_or_a_loan_takes_an_earning_category(client, books):
    bare = _entry(client, leg(books["bank"], "debit", "50"), leg(books["fund"], "credit", "50"))
    assert bare.status_code == 400 and "Redeemed" in bare.text
    redeemed = {"category_id": books["redeemed"]["id"]}
    sold = _entry(client, leg(books["bank"], "debit", "50"), leg(books["fund"], "credit", "50", **redeemed))
    assert sold.status_code == 201, sold.text
    borrowed = {"category_id": books["borrowed"]["id"]}
    lent = _entry(client, leg(books["bank"], "debit", "500"), leg(books["home"], "credit", "500", **borrowed))
    assert lent.status_code == 201, lent.text
    assert _budget(client)["ready_to_assign"] == "1550.00", "what came back is money to assign"


def test_an_earning_category_cannot_go_on_money_into_an_investment(client, books):
    wrong = {"category_id": books["redeemed"]["id"]}
    response = _entry(client, leg(books["fund"], "debit", "100", **wrong), leg(books["bank"], "credit", "100"))
    assert response.status_code == 400, response.text


def test_an_entry_wholly_outside_the_budget_needs_no_category_and_is_not_counted(client, books):
    before = _budget(client)
    response = _entry(client, leg(books["home"], "debit", "200"), leg(books["fund"], "credit", "200"))
    assert response.status_code == 201, response.text
    after = _budget(client)
    assert after["ready_to_assign"] == before["ready_to_assign"] and after["cash"] == before["cash"]


def test_statement_days_belong_to_a_credit_account(client):
    response = client.post(
        "/api/accounts/", json={"name": "Car loan", "type": "liabilities.loan", "statement_day": 5, "due_day": 20}
    )
    assert response.status_code in (400, 422) and "Credit" in response.text
