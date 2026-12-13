"""Reserve and Loan accounts sit outside the budget; Cash and Credit inside. Money that crosses the edge carries a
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
    assert every[books["fund"]["parent_id"]]["name"] == "Reserve"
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


# ---- interest on a loan, income on a reserve: wholly outside the budget, so no category is taken -------------------


def _form(*rows, kind="expense"):
    return {"kind": kind, "rows": list(rows)}


def _row(choice, side, amount, **extra):
    return {"choice": choice, "side": side, "amount": amount, **extra}


def test_interest_added_to_a_loan_has_no_category(client, books, root_accounts):
    before = _budget(client)
    saved = client.post(
        "/api/entries", json=_form(_row(books["home"]["id"], "credit", "750"), _row(None, "debit", "750"))
    )
    assert saved.status_code == 201, saved.text
    found = client.get(f"/api/transactions/{saved.json()['transaction_id']}").json()
    assert sorted((p["account_id"], p["side"], p["category_id"]) for p in found["postings"]) == sorted(
        [(books["home"]["id"], "credit", None), (root_accounts["Expenses"], "debit", None)]
    ), "money that stays outside the budget has no category, not even Uncategorised"
    assert client.get(f"/api/accounts/{books['home']['id']}").json()["balance"] == "750.00"
    after = _budget(client)
    assert after["ready_to_assign"] == before["ready_to_assign"] and after["activity"] == before["activity"]


def test_money_that_stays_outside_the_budget_takes_no_category(client, books, root_accounts):
    interest = category(client, "Interest")
    saved = client.post(
        "/api/entries",
        json=_form(_row(books["home"]["id"], "credit", "750"), _row(interest["id"], "debit", "750")),
    )
    assert saved.status_code == 400 and "takes no category" in saved.text, saved.text
    emi = {"category_id": books["emi"]["id"]}
    moved = _entry(client, leg(books["home"], "debit", "200", **emi), leg(books["fund"], "credit", "200"))
    assert moved.status_code == 400 and "takes no category" in moved.text, moved.text
    bare = _entry(
        client,
        leg(books["home"], "credit", "10"),
        {"account_id": root_accounts["Expenses"], "side": "debit", "amount": "10"},
    )
    assert bare.status_code == 201, bare.text
    assert {p["category_id"] for p in bare.json()["postings"]} == {None}


def test_income_earned_on_a_reserve_has_no_category(client, books):
    saved = client.post(
        "/api/entries",
        json=_form(_row(None, "credit", "40"), _row(books["fund"]["id"], "debit", "40"), kind="income"),
    )
    assert saved.status_code == 201, saved.text
    assert client.get(f"/api/accounts/{books['fund']['id']}").json()["balance"] == "40.00"


def test_spending_from_the_budget_with_no_category_waits_as_uncategorised(client, books):
    saved = client.post(
        "/api/entries", json=_form(_row(books["bank"]["id"], "credit", "30"), _row(None, "debit", "30"))
    )
    assert saved.status_code == 201, saved.text
    lines = client.get(f"/api/transactions/{saved.json()['transaction_id']}").json()["postings"]
    built_in = {c["id"] for c in client.get("/api/categories/").json() if c["system_key"] == "uncategorised.spending"}
    assert [p["category_id"] for p in lines if p["side"] == "debit"] == [*built_in]


def test_editing_interest_opens_with_no_category(client, books):
    saved = client.post(
        "/api/entries", json=_form(_row(books["home"]["id"], "credit", "750"), _row(None, "debit", "750"))
    ).json()
    form = client.get(f"/api/views/entry-form?transaction_id={saved['transaction_id']}")
    assert form.status_code == 200, form.text
    to = form.json()["to_rows"]
    assert len(to) == 1 and to[0]["choice"] is None and to[0]["amount"] == "750.00", to
    again = client.put(
        f"/api/entries/{saved['transaction_id']}",
        json=_form(_row(books["home"]["id"], "credit", "800"), _row(None, "debit", "800")),
    )
    assert again.status_code == 200, again.text


def test_monthly_interest_can_be_a_recurring_rule_with_no_category(client, books, root_accounts):
    body = {
        "payee": "Bank",
        "comment": "",
        "tags": [],
        "rows": [_row(books["home"]["id"], "credit", "750"), _row(None, "debit", "750")],
        "frequency": "monthly",
        "every": 1,
        "start_date": "2999-01-05",
        "end_date": None,
    }
    made = client.post("/api/recurring/form", json=body)
    assert made.status_code == 201, made.text
    rule = made.json()
    assert (rule["from_account_id"], rule["to_account_id"], rule["category_id"]) == (
        books["home"]["id"],
        root_accounts["Expenses"],
        None,
    )
    body["rows"][0] = _row(books["bank"]["id"], "credit", "750")
    later = client.post("/api/recurring/form", json=body)  # filed later, as the Add screen's entries are
    assert later.status_code == 201, later.text
    interest = category(client, "Interest")
    body["rows"] = [_row(books["home"]["id"], "credit", "750"), _row(interest["id"], "debit", "750")]
    labelled = client.post("/api/recurring/form", json=body)
    assert labelled.status_code == 400 and "takes no category" in labelled.text, labelled.text
