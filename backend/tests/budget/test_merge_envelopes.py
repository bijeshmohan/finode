"""Merging one envelope into another (2026-12-22): its legs become the other's, a move or an entry with both adds them
up, and neither Unallocated nor the books change. (tests/conftest.py checks after every test that the two ledgers
agree.)"""

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlmodel import func, select

from finode.clock import local_today
from finode.models import Leg, Move
from tests.books import new_envelope
from tests.budget.test_budget import account
from tests.budget.test_budget_ledger import legs_of, record
from tests.conftest import TEST_USER_ID
from tests.mcputil import ToolFailed, make_token, mcp_client, payload, running_app
from tests.svc import envelopes, report


@pytest.fixture
def books(client, root_accounts):
    made = {
        "bank": account(client, root_accounts, "Bank", "Assets"),
        "food": new_envelope(client, "Food"),
        "snacks": new_envelope(client, "Snacks"),
        "rent": new_envelope(client, "Rent"),
        "expenses": {"id": root_accounts["Expenses"]},
        "income": {"id": root_accounts["Income"]},
    }
    record(client, made["bank"], made["income"], "1000")
    return made


def move(client, amount, source=None, target=None, **extra):
    body = {"amount": amount, **extra}
    if source:
        body["from_envelope_id"] = source["id"]
    if target:
        body["to_envelope_id"] = target["id"]
    response = client.post("/api/envelopes/moves", json=body)
    assert response.status_code == 201, response.text


def merge(client, source, target, **params):
    return client.post(f"/api/envelopes/{source['id']}/merge", params=params, json={"into": target["id"]})


def balances(client, as_of=None) -> dict[str, str]:
    data = envelopes(client, as_of) if as_of else envelopes(client)
    return {e["name"]: e["balance"] for e in data["envelopes"]} | {"Unallocated": data["unallocated"]}


def test_everything_in_it_becomes_the_others(client, session, books):
    b = books
    move(client, "300", target=b["food"])
    move(client, "200", target=b["snacks"], note="Weekly")
    move(client, "50", b["snacks"], b["rent"])
    move(client, "20", b["snacks"], b["food"])  # between the two: it cancels out
    move(client, "10", source=b["snacks"])
    only = record(client, b["expenses"], b["bank"], "30", (b["snacks"], "30"))
    both = record(client, b["expenses"], b["bank"], "100", (b["snacks"], "25"), (b["food"], "60"))
    refund = record(client, b["bank"], b["expenses"], "15", (b["snacks"], "5"), (b["food"], "10"))
    before = balances(client)
    assert (before["Food"], before["Snacks"]) == ("270.00", "70.00")

    preview = merge(client, b["snacks"], b["food"], dry_run=True).json()
    assert preview == {
        "dry_run": True,
        "merged": False,
        "source": "Snacks",
        "into": "Food",
        "balance_moved": "70.00",
        "into_balance": "270.00",
        "balance_after": "340.00",
        "entries_moved": 3,
        "fills_moved": 3,
        "moves_dropped": 1,
    }
    assert balances(client) == before, "a dry run changes nothing"

    done = merge(client, b["snacks"], b["food"])
    assert done.status_code == 200 and done.json() == preview | {"dry_run": False, "merged": True}
    assert balances(client) == {"Food": "340.00", "Rent": "50.00", "Unallocated": before["Unallocated"]}
    assert client.get(f"/api/envelopes/{b['snacks']['id']}").status_code == 404
    assert legs_of(session, only["id"]) == {"Food": "-30.00", "Outflow": "30.00"}
    assert legs_of(session, both["id"]) == {"Food": "-85.00", "Unallocated": "-15.00", "Outflow": "100.00"}
    assert legs_of(session, refund["id"]) == {"Food": "15.00", "Inflow": "-15.00"}

    register = client.get(f"/api/views/envelope/{b['food']['id']}").json()["lines"]
    assert register[0]["balance"] == "340.00"
    assert sorted(line["kind"] for line in register) == [
        "fill", "fill", "move_out", "refund", "spend", "spend", "take_back",
    ]  # fmt: skip
    assert "Weekly" in {line["note"] for line in register}
    sums = session.exec(select(func.sum(Leg.amount)).group_by(Leg.move_id)).all()
    assert len(sums) == session.exec(select(func.count()).select_from(Move)).one(), "no move is left without legs"
    assert all(Decimal(total) == 0 for total in sums)
    assert report(client, "trial-balance")["balanced"]


def test_a_shortfall_carries_over_and_so_does_what_is_dated_ahead(client, books):
    b = books
    ahead = local_today() + timedelta(days=9)
    move(client, "500", target=b["food"])
    move(client, "40", target=b["snacks"], date=ahead.isoformat())
    record(client, b["expenses"], b["bank"], "200", (b["snacks"], "200"))
    assert merge(client, b["snacks"], b["food"]).json()["balance_after"] == "300.00"
    assert balances(client)["Food"] == "300.00"
    assert balances(client, ahead)["Food"] == "340.00"


def test_an_unused_or_a_closed_envelope_can_be_folded_away(client, books):
    b = books
    move(client, "40", target=b["snacks"])
    client.post(f"/api/envelopes/{b['snacks']['id']}/close")
    assert merge(client, b["snacks"], b["food"]).status_code == 200
    assert merge(client, b["rent"], b["food"]).json()["entries_moved"] == 0
    assert balances(client) == {"Food": "0.00", "Unallocated": "1000.00"}
    new_envelope(client, "Snacks")  # its name is free again


def test_what_is_refused(client, books):
    b = books
    itself = merge(client, b["food"], b["food"])
    assert itself.status_code == 400 and "into itself" in itself.text
    client.post(f"/api/envelopes/{b['rent']['id']}/close")
    closed = merge(client, b["food"], b["rent"])
    assert closed.status_code == 400 and "'Rent' is closed" in closed.text
    assert merge(client, b["food"], b["bank"]).status_code == 404
    assert merge(client, b["bank"], b["food"]).status_code == 404


@pytest.mark.anyio
async def test_assistants_can_rename_and_merge_when_they_may_manage(client, session, books):
    move(client, "70", target=books["snacks"])
    async with running_app(session):
        async with mcp_client(make_token(session, TEST_USER_ID, name="Writer")) as c:
            with pytest.raises(ToolFailed, match="not manage"):
                payload(await c.call_tool("update_envelope", {"envelope": "Snacks", "name": "Treats"}))
            with pytest.raises(ToolFailed, match="not manage"):
                payload(await c.call_tool("merge_envelopes", {"envelope": "Snacks", "into": "Food"}))
            seen = payload(
                await c.call_tool("merge_envelopes", {"envelope": "Snacks", "into": "Food", "dry_run": True})
            )
            assert seen["balance_after"] == "70.00" and seen["merged"] is False
        async with mcp_client(make_token(session, TEST_USER_ID, scope="manage", name="Manager")) as c:
            renamed = payload(
                await c.call_tool("update_envelope", {"envelope": "snacks", "name": "Treats", "details": "sweets"})
            )
            assert renamed["updated"]["envelope"] == "Treats" and renamed["updated"]["details"] == "sweets"
            with pytest.raises(ToolFailed, match="already have an envelope called 'Food'"):
                payload(await c.call_tool("update_envelope", {"envelope": "Treats", "name": "food"}))
            with pytest.raises(ToolFailed, match="nothing to change"):
                payload(await c.call_tool("update_envelope", {"envelope": "Treats"}))
            done = payload(await c.call_tool("merge_envelopes", {"envelope": books["snacks"]["id"], "into": "Food"}))
            assert done["merged"] and done["into_id"] == books["food"]["id"] and done["balance_moved"] == "70.00"
    assert balances(client)["Food"] == "70.00"
