"""Classic envelopes (docs/developer/envelopes.md): balances that carry forward, Unallocated, fills and moves, the
register, short envelopes that stay short until covered."""

from datetime import timedelta

import pytest

from finode.clock import local_today
from tests.budget.test_budget import account, assign, move

TODAY = local_today()
THIS_MONTH = TODAY.replace(day=1)
LAST_MONTH = (THIS_MONTH - timedelta(days=1)).replace(day=1)


@pytest.fixture
def books(client, root_accounts):
    bank = account(client, root_accounts, "Bank", "Assets", balance="1000")
    salary = account(client, root_accounts, "Salary", "Income")
    food = account(client, root_accounts, "Food", "Expenses")
    rent = account(client, root_accounts, "Rent", "Expenses")
    return {"bank": bank, "salary": salary, "food": food, "rent": rent}


def envelopes(client, as_of=None):
    response = client.get("/api/envelopes/", params={"as_of": as_of.isoformat()} if as_of else {})
    assert response.status_code == 200, response.text
    return response.json()


def envelope(data, name):
    return next(e for e in data["envelopes"] if e["name"] == name)


def fill(client, category, amount, on=None, **extra):
    body = {"to_category_id": category["id"], "amount": amount, **extra}
    if on:
        body["date"] = on.isoformat()
    response = client.post("/api/envelopes/moves", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_unallocated_is_the_money_not_in_an_envelope(client, books):
    data = envelopes(client)
    assert data["unallocated"] == "1000.00" and data["in_envelopes"] == "0.00" and data["started"] is None
    assert {e["name"] for e in data["envelopes"]} == {"Food", "Rent"}
    fill(client, books["food"], "300")
    data = envelopes(client)
    assert data["unallocated"] == "700.00" and envelope(data, "Food")["balance"] == "300.00"
    assert envelope(data, "Food")["last"] == {"kind": "fill", "amount": "300.00", "date": TODAY.isoformat()}
    assert data["envelopes"][0]["name"] == "Food", "biggest first"


def test_spending_comes_out_of_its_envelope_and_income_lands_in_unallocated(client, books):
    fill(client, books["food"], "300")
    move(client, books["bank"], books["food"], "120")
    move(client, books["salary"], books["bank"], "500")
    data = envelopes(client)
    assert envelope(data, "Food")["balance"] == "180.00"
    assert data["unallocated"] == "1200.00", "1000 - 120 + 500 - 180 in Food"
    assert envelope(data, "Food")["last"]["kind"] == "spend"


def test_a_short_envelope_stays_short_until_covered(client, books):
    """No monthly reset: overspending last month is still in the envelope this month."""
    fill(client, books["food"], "100", on=LAST_MONTH)
    move(client, books["bank"], books["food"], "150", on=LAST_MONTH.isoformat())
    data = envelopes(client)
    food = envelope(data, "Food")
    assert food["balance"] == "-50.00" and food["short"] and data["short_total"] == "50.00"
    assert data["envelopes"][0]["name"] == "Food", "short envelopes come first"
    assert data["unallocated"] == "900.00", "850 in the bank, and Food is 50 below zero"
    fill(client, books["food"], "50")
    assert envelope(envelopes(client), "Food")["balance"] == "0.00"


def test_moving_between_envelopes_and_taking_back(client, books):
    fill(client, books["food"], "300")
    moved = client.post(
        "/api/envelopes/moves",
        json={"from_category_id": books["food"]["id"], "to_category_id": books["rent"]["id"], "amount": "100"},
    )
    assert moved.status_code == 201, moved.text
    back = client.post("/api/envelopes/moves", json={"from_category_id": books["food"]["id"], "amount": "50"})
    assert back.status_code == 201, back.text
    data = envelopes(client)
    assert envelope(data, "Food")["balance"] == "150.00" and envelope(data, "Rent")["balance"] == "100.00"
    assert data["unallocated"] == "750.00"


def test_taking_out_more_than_is_in_it_needs_a_yes(client, books):
    fill(client, books["food"], "100")
    refused = client.post("/api/envelopes/moves", json={"from_category_id": books["food"]["id"], "amount": "150"})
    assert refused.status_code == 400 and "holds only 100" in refused.json()["detail"]
    fill_back = client.post(
        "/api/envelopes/moves",
        json={"from_category_id": books["food"]["id"], "amount": "150", "allow_short": True},
    )
    assert fill_back.status_code == 201
    assert envelope(envelopes(client), "Food")["balance"] == "-50.00"


def test_refusals(client, books):
    def post(**body):
        return client.post("/api/envelopes/moves", json={"amount": "1", **body})

    assert post().status_code == 400, "no envelope at all"
    assert post(from_category_id=books["food"]["id"], to_category_id=books["food"]["id"]).status_code == 400
    assert post(to_category_id=books["salary"]["id"]).status_code == 400, "income is not an envelope"
    assert (
        client.post("/api/envelopes/moves", json={"to_category_id": books["food"]["id"], "amount": "0"}).status_code
        == 422
    )
    assert (
        client.post("/api/envelopes/moves", json={"to_category_id": books["food"]["id"], "amount": "1.234"}).status_code
        == 400
    )
    missing = "00000000-0000-4000-8000-000000000001"
    assert post(to_category_id=missing).status_code == 404
    assert client.get(f"/api/envelopes/{missing}").status_code == 404


def test_the_register_shows_the_balance_after_each_line(client, books):
    fill(client, books["food"], "300", on=LAST_MONTH)
    move(client, books["bank"], books["food"], "120", on=LAST_MONTH.isoformat())
    client.post(
        "/api/envelopes/moves",
        json={"from_category_id": books["food"]["id"], "to_category_id": books["rent"]["id"], "amount": "30"},
    )
    detail = client.get(f"/api/envelopes/{books['food']['id']}").json()
    assert detail["envelope"]["balance"] == "150.00"
    lines = [(l["kind"], l["amount"], l["balance"]) for l in detail["lines"]]
    assert lines == [("move_out", "-30.00", "150.00"), ("spend", "-120.00", "180.00"), ("fill", "300.00", "300.00")]
    assert detail["lines"][0]["other_name"] == "Rent" and detail["lines"][1]["transaction_id"]


def test_a_fill_can_be_changed_or_deleted(client, books):
    made = fill(client, books["food"], "300")
    changed = client.patch(f"/api/envelopes/moves/{made['id']}", json={"amount": "200", "note": "less"})
    assert changed.status_code == 200 and changed.json()["note"] == "less"
    assert envelope(envelopes(client), "Food")["balance"] == "200.00"
    assert client.delete(f"/api/envelopes/moves/{made['id']}").status_code == 204
    assert envelope(envelopes(client), "Food")["balance"] == "0.00"
    assert client.delete(f"/api/envelopes/moves/{made['id']}").status_code == 404


def test_filling_several_at_once(client, books):
    response = client.post(
        "/api/envelopes/fill", json={"fills": {books["food"]["id"]: "200", books["rent"]["id"]: "500"}}
    )
    assert response.status_code == 201 and len(response.json()) == 2
    assert envelopes(client)["unallocated"] == "300.00"
    assert client.post("/api/envelopes/fill", json={"fills": {books["food"]["id"]: "0"}}).status_code == 400


def test_a_fill_dated_ahead_counts_from_its_day(client, books):
    fill(client, books["food"], "300", on=TODAY + timedelta(days=3))
    assert envelope(envelopes(client), "Food")["balance"] == "0.00"
    assert envelope(envelopes(client, TODAY + timedelta(days=3)), "Food")["balance"] == "300.00"


def test_the_monthly_plan_counts_as_fills_until_the_apps_move(client, books):
    assign(client, books["food"], "300", month=LAST_MONTH)
    move(client, books["bank"], books["food"], "350", on=LAST_MONTH.isoformat())
    data = envelopes(client)
    assert data["started"] == LAST_MONTH.isoformat()
    assert envelope(data, "Food")["balance"] == "-50.00"


def test_spending_before_the_first_fill_is_in_no_envelope(client, books):
    move(client, books["bank"], books["food"], "100", on=LAST_MONTH.isoformat())
    fill(client, books["food"], "50")
    assert envelope(envelopes(client), "Food")["balance"] == "50.00"


def test_uncategorised_spending_lowers_unallocated(client, books, root_accounts):
    fill(client, books["food"], "100")
    expenses = root_accounts["Expenses"]
    response = client.post(
        "/api/transactions/",
        json={
            "postings": [
                {"account_id": expenses, "side": "debit", "amount": "40"},
                {"account_id": books["bank"]["id"], "side": "credit", "amount": "40"},
            ]
        },
    )
    assert response.status_code == 201, response.text
    data = envelopes(client)
    assert "Uncategorised" not in {e["name"] for e in data["envelopes"]}
    assert data["unallocated"] == "860.00"


def test_merging_categories_moves_their_fills(client, books):
    fill(client, books["food"], "100")
    fill(client, books["rent"], "40")
    client.post(
        "/api/envelopes/moves",
        json={"from_category_id": books["food"]["id"], "to_category_id": books["rent"]["id"], "amount": "10"},
    )
    response = client.post(f"/api/categories/{books['food']['id']}/merge", json={"into": books["rent"]["id"]})
    assert response.status_code == 200, response.text
    data = envelopes(client)
    assert envelope(data, "Rent")["balance"] == "140.00" and data["unallocated"] == "860.00"


def test_backup_round_trip_keeps_the_moves(client, books):
    fill(client, books["food"], "100", note="payday")
    backup = client.get("/api/backup").json()
    assert backup["envelope_moves"] == [
        {
            "date": TODAY.isoformat(),
            "from_category_id": None,
            "to_category_id": books["food"]["id"],
            "amount": "100.00",
            "note": "payday",
        }
    ]


def test_the_envelopes_page_and_an_envelopes_page(client, books):
    view = client.get("/api/views/envelopes").json()
    assert view["show_intro"] and view["has_budget_accounts"] and view["unallocated"] == "1000.00"
    fill(client, books["food"], "300")
    move(client, books["bank"], books["food"], "120")
    move(client, books["bank"], books["rent"], "40")
    view = client.get("/api/views/envelopes").json()
    assert not view["show_intro"]
    assert [r["name"] for r in view["short"]] == ["Rent"] and view["short"][0]["percent"] is None
    food = view["rows"][0]
    assert (food["name"], food["balance"], food["percent"], food["last_kind"]) == ("Food", "180.00", 60, "spend")
    page = client.get(f"/api/views/envelope/{books['food']['id']}").json()
    assert (page["filled_this_month"], page["spent_this_month"], page["moved_out_this_month"]) == (
        "300.00",
        "120.00",
        "0.00",
    )
    assert [o["name"] for o in page["others"]] == ["Rent"] and len(page["lines"]) == 2
    assert client.get(f"/api/views/envelope/{books['salary']['id']}").status_code == 400
