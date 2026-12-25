"""Classic envelopes (docs/developer/envelopes.md): balances that carry forward, Unallocated, fills and moves, the
register, short envelopes that stay short until covered. Envelopes are apart from categories (2026-12-19): spending
leaves one by an entry's envelope split."""

from datetime import timedelta

import pytest

from finode.clock import local_today
from tests.books import new_envelope
from tests.budget.test_budget import account, assign, move
from tests.svc import envelopes

TODAY = local_today()
THIS_MONTH = TODAY.replace(day=1)
LAST_MONTH = (THIS_MONTH - timedelta(days=1)).replace(day=1)


@pytest.fixture
def books(client, root_accounts):
    bank = account(client, root_accounts, "Bank", "Assets", balance="1000")
    salary = account(client, root_accounts, "Salary", "Income")
    food = new_envelope(client, "Food")
    rent = new_envelope(client, "Rent")
    return {"bank": bank, "salary": salary, "food": food, "rent": rent}


def envelope(data, name):
    return next(e for e in data["envelopes"] if e["name"] == name)


def fill(client, category, amount, on=None, **extra):
    body = {"to_envelope_id": category["id"], "amount": amount, **extra}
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
        json={"from_envelope_id": books["food"]["id"], "to_envelope_id": books["rent"]["id"], "amount": "100"},
    )
    assert moved.status_code == 201, moved.text
    back = client.post("/api/envelopes/moves", json={"from_envelope_id": books["food"]["id"], "amount": "50"})
    assert back.status_code == 201, back.text
    data = envelopes(client)
    assert envelope(data, "Food")["balance"] == "150.00" and envelope(data, "Rent")["balance"] == "100.00"
    assert data["unallocated"] == "750.00"


def test_taking_out_more_than_is_in_it_needs_a_yes(client, books):
    fill(client, books["food"], "100")
    refused = client.post("/api/envelopes/moves", json={"from_envelope_id": books["food"]["id"], "amount": "150"})
    assert refused.status_code == 400 and "holds only 100" in refused.json()["detail"]
    fill_back = client.post(
        "/api/envelopes/moves",
        json={"from_envelope_id": books["food"]["id"], "amount": "150", "allow_short": True},
    )
    assert fill_back.status_code == 201
    assert envelope(envelopes(client), "Food")["balance"] == "-50.00"


def test_refusals(client, books):
    def post(**body):
        return client.post("/api/envelopes/moves", json={"amount": "1", **body})

    assert post().status_code == 400, "no envelope at all"
    assert post(from_envelope_id=books["food"]["id"], to_envelope_id=books["food"]["id"]).status_code == 400
    assert post(to_envelope_id=books["salary"]["id"]).status_code == 404, "an account is not an envelope"
    assert (
        client.post("/api/envelopes/moves", json={"to_envelope_id": books["food"]["id"], "amount": "0"}).status_code
        == 422
    )
    assert (
        client.post("/api/envelopes/moves", json={"to_envelope_id": books["food"]["id"], "amount": "1.234"}).status_code
        == 400
    )
    missing = "00000000-0000-4000-8000-000000000001"
    assert post(to_envelope_id=missing).status_code == 404
    assert client.get(f"/api/views/envelope/{missing}").status_code == 404


def test_the_register_shows_the_balance_after_each_line(client, books):
    fill(client, books["food"], "300", on=LAST_MONTH)
    move(client, books["bank"], books["food"], "120", on=LAST_MONTH.isoformat())
    client.post(
        "/api/envelopes/moves",
        json={"from_envelope_id": books["food"]["id"], "to_envelope_id": books["rent"]["id"], "amount": "30"},
    )
    detail = client.get(f"/api/views/envelope/{books['food']['id']}").json()
    assert detail["envelope"]["balance"] == "150.00"
    lines = [(l["kind"], l["amount"], l["balance"]) for l in detail["lines"]]
    assert lines == [("move_out", "-30.00", "150.00")], "only this month's"
    assert detail["lines"][0]["other_name"] == "Rent"
    assert (detail["month"]["opening"], detail["month"]["moved_out"], detail["month"]["closing"]) == (
        "180.00",
        "30.00",
        "150.00",
    ), "what last month left carries on"


def test_an_envelopes_past_month_is_its_own_lines_and_where_it_ended(client, books):
    fill(client, books["food"], "300", on=LAST_MONTH)
    move(client, books["bank"], books["food"], "120", on=LAST_MONTH.isoformat())
    fill(client, books["food"], "50")
    page = f"/api/views/envelope/{books['food']['id']}"
    last = client.get(page, params={"month": f"{LAST_MONTH:%Y-%m}"}).json()
    assert [(l["kind"], l["amount"], l["balance"]) for l in last["lines"]] == [
        ("spend", "-120.00", "180.00"),
        ("fill", "300.00", "300.00"),
    ]
    assert last["month"] == {
        "month": f"{LAST_MONTH:%Y-%m}",
        "current": False,
        "opening": "0.00",
        "closing": "180.00",
        "filled": "300.00",
        "spent": "120.00",
        "moved_out": "0.00",
    }
    assert last["envelope"]["balance"] == "230.00", "the row is today's"
    for junk in ("soon", "2999-01"):
        got = client.get(page, params={"month": junk}).json()["month"]
        assert got["month"] == f"{TODAY:%Y-%m}" and got["current"], f"{junk}: this month"
    before = client.get(page, params={"month": "2001-01"}).json()
    assert before["lines"] == [] and before["month"]["opening"] == before["month"]["closing"] == "0.00"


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


def test_a_split_before_the_first_fill_still_comes_out_of_its_envelope(client, books):
    move(client, books["bank"], books["food"], "100", on=LAST_MONTH.isoformat())
    fill(client, books["food"], "50")
    assert envelope(envelopes(client), "Food")["balance"] == "-50.00", "the person said Food paid"


def test_spending_in_no_envelope_lowers_unallocated_and_waits(client, books, root_accounts):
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
    assert data["unallocated"] == "860.00" and (data["to_file"], data["to_file_total"]) == (1, "40.00")
    waiting = client.get("/api/views/to-file").json()
    assert waiting["count"] == 1 and waiting["entries"][0]["left"] == "40.00"
    assert [e["name"] for e in waiting["envelopes"]] == ["Food", "Rent"]


def test_backup_round_trip_keeps_the_moves(client, books):
    fill(client, books["food"], "100", note="payday")
    backup = client.get("/api/backup").json()
    assert backup["envelope_moves"] == [
        {
            "date": TODAY.isoformat(),
            "from_envelope_id": None,
            "to_envelope_id": books["food"]["id"],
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
    assert page["month"] == {
        "month": f"{TODAY:%Y-%m}",
        "current": True,
        "opening": "0.00",
        "closing": "180.00",
        "filled": "300.00",
        "spent": "120.00",
        "moved_out": "0.00",
    }
    assert [o["name"] for o in page["others"]] == ["Rent"] and len(page["lines"]) == 2
    assert client.get(f"/api/views/envelope/{books['salary']['id']}").status_code == 404
