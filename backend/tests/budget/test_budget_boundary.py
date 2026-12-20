"""Reserve and Loan accounts sit outside the budget; Cash and Credit inside. Since 2026-12-19 a category is an account
under Expenses or Income, and money that crosses the edge (a SIP, an EMI, money redeemed) is a transfer: it needs no
category, and what the budget needs to know it learns from the entry's envelopes. A category named on a Reserve's or a
Loan's line is not kept. Interest on a loan may go to a category (Expenses:Interest) or wait on the root."""

import pytest

from tests.books import category, fill, leg, new_envelope, split
from tests.svc import envelopes, month


def _account(client, name, key, **extra):
    response = client.post("/api/accounts/", json={"name": name, "type": key, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def _entry(client, *legs, envelopes=None):
    return client.post("/api/transactions/", json={"postings": list(legs), "envelopes": envelopes or []})


def _budget(client):
    """This month's lines, with Unallocated and the budget's money from the envelopes."""
    both = envelopes(client)
    return {**month(client), "unallocated": both["unallocated"], "cash": both["cash"]}


@pytest.fixture
def books(client):
    return {
        "bank": _account(client, "HDFC", "assets.cash", balance="1000"),
        "fund": _account(client, "Index fund", "assets.investment"),
        "home": _account(client, "Home loan", "liabilities.loan"),
        "sip": category(client, "SIP"),
        "emi": category(client, "EMI"),
        "redeemed": category(client, "Redeemed", kind="income"),
        "borrowed": category(client, "Borrowed", kind="income"),
    }


def test_investment_and_loan_sit_under_their_own_parents(client, books):
    every = {a["id"]: a for a in client.get("/api/accounts/").json()}
    assert every[books["fund"]["parent_id"]]["name"] == "Reserve"
    assert every[books["home"]["parent_id"]]["name"] == "Loan"
    assert _entry(client, leg(books["fund"], "debit", "300"), leg(books["home"], "credit", "300")).status_code == 201
    assert _budget(client)["cash"] == "1000.00", "only Cash and Credit are in the budget's money"


def _waiting(client):
    return client.get("/api/views/to-categorise").json()["entries"]


def test_money_into_an_investment_is_a_transfer_that_waits_for_no_category(client, books):
    bare = _entry(client, leg(books["fund"], "debit", "100"), leg(books["bank"], "credit", "100"))
    assert bare.status_code == 201, bare.text
    assert _waiting(client) == [], "a SIP is a transfer: there is nothing to categorise"
    assert {p["category_id"] for p in bare.json()["postings"]} == {None}
    data = _budget(client)
    assert (data["unfiled"], data["unallocated"]) == ("100.00", "900.00"), "it waits for an envelope instead"


def test_a_sip_is_paid_from_an_envelope(client, books):
    investing = new_envelope(client, "Investing")
    sip = {"category_id": books["sip"]["id"]}
    paid = _entry(
        client,
        leg(books["fund"], "debit", "100", **sip),
        leg(books["bank"], "credit", "100"),
        envelopes=split((investing, "100")),
    )
    assert paid.status_code == 201, paid.text
    data = _budget(client)
    line = next(l for l in data["lines"] if l["name"] == "Investing")
    assert line["activity"] == "100.00" and data["cash"] == "900.00" and data["unfiled"] == "0.00"


def test_money_out_of_an_investment_or_a_loan_needs_no_category(client, books):
    bare = _entry(client, leg(books["bank"], "debit", "50"), leg(books["fund"], "credit", "50"))
    assert bare.status_code == 201, bare.text
    assert _waiting(client) == []
    redeemed = {"category_id": books["redeemed"]["id"]}
    sold = _entry(client, leg(books["bank"], "debit", "50"), leg(books["fund"], "credit", "50", **redeemed))
    assert sold.status_code == 201, sold.text
    borrowed = {"category_id": books["borrowed"]["id"]}
    lent = _entry(client, leg(books["bank"], "debit", "500"), leg(books["home"], "credit", "500", **borrowed))
    assert lent.status_code == 201, lent.text
    assert _budget(client)["unallocated"] == "1600.00", "what came back is unallocated money"


def test_a_salary_paid_partly_into_a_reserve_counts_only_what_reached_the_budget(client, books):
    salary = category(client, "Salary", kind="income")
    made = _entry(
        client,
        leg(salary, "credit", "100"),
        leg(books["bank"], "debit", "88"),
        leg(books["fund"], "debit", "12"),
    )
    assert made.status_code == 201, made.text
    data = _budget(client)
    assert data["unallocated"] == "1088.00" and data["cash"] == "1088.00", data
    assert all(l["activity"] == "0.00" for l in data["lines"]), "nothing is spent: the EPF share is only tracked"
    assert _waiting(client) == [], "one category on the Income line is all it needs"


def test_a_bill_paid_partly_from_a_reserve_spends_only_what_left_the_budget(client, books):
    health, doctor = category(client, "Health"), new_envelope(client, "Doctor")
    assert fill(client, doctor["id"], "10").status_code == 201
    legs = (leg(health, "debit", "100"), leg(books["bank"], "credit", "20"), leg(books["fund"], "credit", "80"))
    too_much = _entry(client, *legs, envelopes=split((doctor, "100")))
    assert too_much.status_code == 400 and "only 20 leaves" in too_much.text, too_much.text
    made = _entry(client, *legs, envelopes=split((doctor, "20")))
    assert made.status_code == 201, made.text
    data = _budget(client)
    line = next(l for l in data["lines"] if l["name"] == "Doctor")
    assert line["activity"] == "20.00" and data["cash"] == "980.00", data
    assert line["available"] == "-10.00", "Doctor had 10 in it and spent 20: it is 10 short"
    assert data["unallocated"] == "990.00", "the short 10 waits to be covered; the 10 that was in it is spent"
    report = client.get("/api/transactions/" + made.json()["id"]).json()
    assert sum(float(p["amount"]) for p in report["postings"] if p["category_id"] == health["id"]) == 100, (
        "the entry itself still says the bill was 100"
    )


def test_a_bill_split_across_categories_and_a_reserve_splits_only_the_budget_part(client, books):
    health, food = category(client, "Health"), category(client, "Food")
    doctor, shop = new_envelope(client, "Doctor"), new_envelope(client, "Shop")
    made = _entry(
        client,
        leg(health, "debit", "60"),
        leg(food, "debit", "40"),
        leg(books["bank"], "credit", "25"),
        leg(books["fund"], "credit", "75"),
        envelopes=split((doctor, "15"), (shop, "10")),
    )
    assert made.status_code == 201, made.text
    lines = {l["name"]: l["activity"] for l in _budget(client)["lines"]}
    assert lines == {"Doctor": "15.00", "Shop": "10.00"}, lines


def test_a_category_named_on_money_into_an_investment_is_not_kept(client, books):
    wrong = {"category_id": books["redeemed"]["id"]}
    response = _entry(client, leg(books["fund"], "debit", "100", **wrong), leg(books["bank"], "credit", "100"))
    assert response.status_code == 201, response.text
    assert {p["category_id"] for p in response.json()["postings"]} == {None}


def test_an_entry_wholly_outside_the_budget_needs_no_category_and_is_not_counted(client, books):
    before = _budget(client)
    response = _entry(client, leg(books["home"], "debit", "200"), leg(books["fund"], "credit", "200"))
    assert response.status_code == 201, response.text
    after = _budget(client)
    assert after["unallocated"] == before["unallocated"] and after["cash"] == before["cash"]


def test_statement_days_belong_to_a_credit_account(client):
    response = client.post(
        "/api/accounts/", json={"name": "Car loan", "type": "liabilities.loan", "statement_day": 5, "due_day": 20}
    )
    assert response.status_code in (400, 422) and "Credit" in response.text


# ---- interest on a loan, income on a reserve: wholly outside the budget, the budget never counts it ----------------


def _form(*rows, kind="expense"):
    return {"kind": kind, "rows": list(rows)}


def _row(choice, side, amount, **extra):
    return {"choice": choice, "side": side, "amount": amount, **extra}


def test_interest_added_to_a_loan_waits_on_the_root_and_the_budget_never_counts_it(client, books, root_accounts):
    before = _budget(client)
    saved = client.post(
        "/api/entries", json=_form(_row(books["home"]["id"], "credit", "750"), _row(None, "debit", "750"))
    )
    assert saved.status_code == 201, saved.text
    found = client.get(f"/api/transactions/{saved.json()['transaction_id']}").json()
    assert sorted((p["account_id"], p["side"], p["category_id"]) for p in found["postings"]) == sorted(
        [(books["home"]["id"], "credit", None), (root_accounts["Expenses"], "debit", root_accounts["Expenses"])]
    ), "on the root, which reads as Uncategorised: it may be filed under a category later"
    assert client.get(f"/api/accounts/{books['home']['id']}").json()["balance"] == "750.00"
    after = _budget(client)
    assert after["unallocated"] == before["unallocated"] and after["activity"] == before["activity"]


def test_money_that_stays_outside_the_budget_may_go_to_a_category(client, books, root_accounts):
    """A category is just where the money went (2026-12-19): loan interest may go to Expenses:Interest."""
    interest = category(client, "Interest")
    before = _budget(client)
    saved = client.post(
        "/api/entries",
        json=_form(_row(books["home"]["id"], "credit", "750"), _row(interest["id"], "debit", "750")),
    )
    assert saved.status_code == 201, saved.text
    found = client.get(f"/api/transactions/{saved.json()['transaction_id']}").json()
    assert interest["id"] in {p["category_id"] for p in found["postings"]}
    after = _budget(client)
    assert after["unallocated"] == before["unallocated"] and after["cash"] == before["cash"]
    emi = {"category_id": books["emi"]["id"]}
    moved = _entry(client, leg(books["home"], "debit", "200", **emi), leg(books["fund"], "credit", "200"))
    assert moved.status_code == 201, moved.text
    assert {p["category_id"] for p in moved.json()["postings"]} == {None}, "a transfer: the label is not kept"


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
    built_in = {c["id"] for c in client.get("/api/categories/").json() if c["system_key"] == "uncategorised.expense"}
    assert [p["category_id"] for p in lines if p["side"] == "debit"] == [*built_in]


def test_editing_interest_opens_uncategorised(client, books):
    saved = client.post(
        "/api/entries", json=_form(_row(books["home"]["id"], "credit", "750"), _row(None, "debit", "750"))
    ).json()
    form = client.get(f"/api/views/entry-form?transaction_id={saved['transaction_id']}")
    assert form.status_code == 200, form.text
    to = form.json()["to_rows"]
    expenses = next(a["id"] for a in client.get("/api/accounts/").json() if a["name"] == "Expenses")
    assert len(to) == 1 and to[0]["choice"] in (None, expenses) and to[0]["amount"] == "750.00", to
    again = client.put(
        f"/api/entries/{saved['transaction_id']}",
        json=_form(_row(books["home"]["id"], "credit", "800"), _row(None, "debit", "800")),
    )
    assert again.status_code == 200, again.text


def test_monthly_interest_can_be_a_recurring_rule_with_or_without_a_category(client, books, root_accounts):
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
    assert labelled.status_code == 201, labelled.text
    assert labelled.json()["category_id"] == interest["id"]
