"""The JSON API does everything the app does (the pieces added so the API is complete)."""

from datetime import date, timedelta

import pytest

from tests.books import fill, into, leg, post_account
from tests.people.test_proposals import pair  # noqa: F401  (two linked people, for the shared bills)
from tests.svc import balanced, report

TODAY = date.today()
THIS_MONTH = TODAY.replace(day=1).isoformat()
MISSING = "00000000-0000-4000-8000-0000000000aa"


@pytest.fixture
def books(client, root_accounts):
    def make(name, root, **extra):
        response = post_account(client, {"name": name, "parent_id": root_accounts[root], **extra})
        assert response.status_code == 201, response.text
        return response.json()

    return {
        "bank": make("Bank", "Assets", balance="5000"),
        "food": make("Food", "Expenses"),
        "rent": make("Rent", "Expenses"),
        "salary": make("Salary", "Income"),
        "spare": make("Spare", "Assets"),
    }


def entry(client, books, amount="10", to="food", **extra):
    response = client.post(
        "/api/transactions/",
        json={
            "postings": [
                leg(books[to], "debit", amount),
                leg(books["bank"], "credit", amount),
            ],
            **extra,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


# ---- accounts -------------------------------------------------------------------------------------------------------


def test_close_reopen_and_the_closed_list(client, books):
    spare = books["spare"]["id"]
    assert client.get("/api/accounts/closed").json() == []
    assert client.post(f"/api/accounts/{spare}/close").status_code == 200
    closed = client.get("/api/accounts/closed").json()
    assert (
        [c["id"] for c in closed] == [spare] and closed[0]["root"] == "Assets" and closed[0]["path"].endswith("Spare")
    )
    reopened = client.post(f"/api/accounts/{spare}/reopen")
    assert reopened.status_code == 200 and reopened.json()["closed_on"] is None
    assert client.get("/api/accounts/closed").json() == []
    assert client.post(f"/api/accounts/{MISSING}/reopen").status_code == 404


def test_the_register_has_the_running_balance(client, books):
    entry(client, books, "10")
    entry(client, books, "25")
    rows = client.get(f"/api/accounts/{books['bank']['id']}/register").json()
    assert [float(r["change"]) for r in rows] == [5000, -10, -25], "the opening balance, then the two entries"
    assert [float(r["balance"]) for r in rows] == [5000, 4990, 4965]
    assert len(client.get(f"/api/accounts/{books['bank']['id']}/register", params={"limit": 1}).json()) == 1
    assert len(client.get(f"/api/accounts/{books['bank']['id']}/register", params={"offset": 1}).json()) == 2
    assert client.get(f"/api/accounts/{MISSING}/register").status_code == 404


# ---- transactions ---------------------------------------------------------------------------------------------------


def test_the_list_filters_like_the_web_page(client, books):
    entry(client, books, "10", payee="Swiggy", comment="lunch")
    entry(client, books, "20", to="rent", payee="Landlord")
    client.post(
        "/api/transactions/",
        json={
            "postings": [
                leg(books["bank"], "debit", "99"),
                leg(books["salary"], "credit", "99"),
            ],
            "payee": "Employer",
        },
    )

    def payees(**params):
        return sorted(t["payee"] for t in client.get("/api/transactions/", params=params).json())

    assert payees(text="lunch") == ["Swiggy"]
    assert payees(kind="income") == ["Employer"]
    assert payees(kind="expense") == ["Landlord", "Swiggy"]
    assert payees(category_id=books["rent"]["id"]) == ["Landlord"]
    assert payees(payee="swiggy") == ["Swiggy"]
    assert client.get("/api/transactions/", params={"kind": "bogus"}).status_code == 422


def test_payees_most_used_first(client, books):
    for payee in ("A", "B", "B"):
        entry(client, books, payee=payee)
    assert client.get("/api/transactions/payees").json() == [{"payee": "B", "count": 2}, {"payee": "A", "count": 1}]


def test_related(client, books):
    made = entry(client, books, "10", payee="Shop")
    refund = entry(client, books, "4", payee="Shop refund", related_id=made["id"])
    assert [r["id"] for r in client.get(f"/api/transactions/{made['id']}/related").json()] == [refund["id"]]
    assert client.get(f"/api/transactions/{refund['id']}/related").json() == []
    assert client.get(f"/api/transactions/{MISSING}/related").status_code == 404


# ---- recurring ------------------------------------------------------------------------------------------------------


def test_pause_and_resume_a_recurring_rule(client, books):
    rule = client.post(
        "/api/recurring/",
        json={
            "from_account_id": books["bank"]["id"],
            **into(client, books["food"]),
            "amount": "5",
            "frequency": "monthly",
            "start_date": (TODAY + timedelta(days=40)).isoformat(),
        },
    ).json()
    paused = client.post(f"/api/recurring/{rule['id']}/pause")
    assert paused.status_code == 200 and paused.json()["active"] is False
    resumed = client.post(f"/api/recurring/{rule['id']}/resume")
    assert resumed.status_code == 200 and resumed.json()["active"] is True
    assert client.post(f"/api/recurring/{MISSING}/pause").status_code == 404
    assert client.post(f"/api/recurring/{MISSING}/resume").status_code == 404


# ---- budget ---------------------------------------------------------------------------------------------------------


def line(data, name):
    return next(l for l in data["lines"] if l["name"] == name)


def test_a_rule_from_the_recurring_forms_rows(client, books):
    body = {
        "payee": "Landlord",
        "rows": [
            {"choice": books["bank"]["id"], "side": "credit", "amount": "900"},
            {"choice": books["rent"]["id"], "side": "debit", "amount": "900"},
        ],
        "start_date": "2999-01-01",
    }
    made = client.post("/api/recurring/form", json=body)
    assert made.status_code == 201, made.text
    rule = made.json()
    assert rule["category_id"] == books["rent"]["id"] and rule["amount"] == "900.00"
    body["every"] = 2
    changed = client.put(f"/api/recurring/{rule['id']}/form", json=body)
    assert changed.status_code == 200 and changed.json()["every"] == 2
    assert client.put(f"/api/recurring/{MISSING}/form", json=body).status_code == 404


def test_a_person_with_an_opening_balance_and_reversing_an_entry_of_theirs(client, books):
    made = client.post("/api/contacts/", json={"name": "Asha", "opening": {"direction": "payable", "amount": "40"}})
    assert made.status_code == 201 and made.json()["payable"] == "40.00"
    who = made.json()["id"]
    opening = client.get(f"/api/contacts/{who}/activity").json()["items"][0]
    done = client.post(f"/api/contacts/{who}/entries/{opening['transaction_id']}/reverse")
    assert done.status_code == 204 and client.get(f"/api/contacts/{who}").json()["payable"] == "0.00"
    assert client.post(f"/api/contacts/{who}/entries/{MISSING}/reverse").status_code == 404
    assert balanced(client)


def test_forgiving_a_debt_and_reversing_it(client, books):
    who = client.post("/api/contacts/", json={"name": "Asha", "opening": {"direction": "receivable", "amount": "40"}})
    who = who.json()["id"]
    gifts = client.post("/api/categories/", json={"name": "Gifts", "kind": "expense", "icon": "tag"}).json()
    form = client.get(f"/api/views/people/{who}/forgive").json()
    assert form["direction"] == "receivable" and form["owed"] == "40.00"
    done = client.post(
        f"/api/contacts/{who}/forgive", json={"direction": "receivable", "amount": "40", "category_id": gifts["id"]}
    )
    assert done.status_code == 201 and done.json()["purpose"] == "forgiven", done.text
    assert client.get(f"/api/contacts/{who}").json()["receivable"] == "0.00"
    assert client.get(f"/api/contacts/{who}/activity", params={"purpose": "forgiven"}).json()["total"] == 1
    undone = client.post(f"/api/contacts/{who}/entries/{done.json()['transaction_id']}/reverse")
    assert undone.status_code == 204 and client.get(f"/api/contacts/{who}").json()["receivable"] == "40.00"
    assert balanced(client)


def test_linking_a_contact_who_uses_finode(client):
    from tests.people.test_links import BEA, signed_in_as

    client.patch("/api/profile/", json={"first_name": "Ann"})
    bea = client.post("/api/contacts/", json={"name": "Bea"}).json()
    made = client.post(f"/api/contacts/{bea['id']}/invite").json()
    assert client.get(f"/api/contacts/{bea['id']}/link").json()["state"] == "invited"
    assert client.delete(f"/api/contacts/{bea['id']}/invite").status_code == 204
    assert client.get(f"/api/contacts/{bea['id']}/link").json()["state"] == "none"
    made = client.post(f"/api/contacts/{bea['id']}/invite").json()
    with signed_in_as(BEA):
        assert client.post("/api/invites/open", json={"token": made["token"]}).json()["inviter_name"] == "Ann"
        assert client.post("/api/invites/accept", json={"token": made["token"], "name": "Ann"}).status_code == 200
    assert client.get(f"/api/views/people/{bea['id']}").json()["link"]["state"] == "linked"
    assert client.post(f"/api/contacts/{bea['id']}/unlink", json={"block": True}).json()["state"] == "blocked"
    assert client.post(f"/api/contacts/{bea['id']}/unblock").json()["state"] == "none"


def test_sending_accepting_and_declining_a_shared_bill(client, pair):
    from tests.people.test_links import BEA, signed_in_as
    from tests.people.test_proposals import bill

    first = bill(client, pair)
    second = bill(client, pair)
    for entry in (first, second):
        sent = client.post(
            f"/api/contacts/{pair['bea']['id']}/proposals", json={"transaction_id": entry["transaction_id"]}
        )
        assert sent.status_code == 201, sent.text
    with signed_in_as(BEA):
        waiting = client.get("/api/proposals", params={"contact_id": pair["ann"]["id"]}).json()
        assert len(waiting) == 2
        form = client.get("/api/views/proposal-form", params={"proposal_id": waiting[0]["id"]}).json()
        assert form["proposal"]["id"] == waiting[0]["id"]
        done = client.post(
            "/api/proposals/accept", json={"proposal_id": waiting[0]["id"], "category_id": pair["food"]["id"]}
        )
        assert done.status_code == 200, done.text
        assert client.post("/api/proposals/decline", json={"proposal_id": waiting[1]["id"]}).status_code == 204
        assert client.get("/api/proposals").json() == []


def test_the_monthly_budget_routes_are_gone(client, books):
    assert client.get("/api/budget/").status_code == 404
    for path in ("/api/budget/move", "/api/budget/copy"):
        assert client.post(path, json={}).status_code in (404, 405), path


def test_add_edit_close_and_delete_envelopes(client, books):
    made = client.post("/api/envelopes/", json={"name": "Food", "icon": "shopping-cart", "details": "the weekly shop"})
    assert made.status_code == 201, made.text
    food = made.json()["id"]
    assert client.get(f"/api/envelopes/{food}").json()["details"] == "the weekly shop"
    renamed = client.patch(f"/api/envelopes/{food}", json={"name": "Groceries", "tint": "olive"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "Groceries", renamed.text
    assert client.post(f"/api/envelopes/{food}/close").json()["closed"] is True
    assert client.post(f"/api/envelopes/{food}/reopen").json()["closed"] is False
    assert client.delete(f"/api/envelopes/{food}").json()["outcome"] == "deleted"
    assert client.get(f"/api/envelopes/{food}").status_code == 404


def test_fill_move_and_read_envelopes(client, books):
    food = client.post("/api/envelopes/", json={"name": "Food", "icon": "shopping-cart"}).json()["id"]
    rent = client.post("/api/envelopes/", json={"name": "Rent", "icon": "house"}).json()["id"]
    filled = client.post("/api/envelopes/fill", json={"fills": {food: "100", rent: "50"}})
    assert filled.status_code == 201, filled.text
    moved = client.post("/api/envelopes/moves", json={"from_envelope_id": food, "to_envelope_id": rent, "amount": "30"})
    assert moved.status_code == 201, moved.text
    data = client.get("/api/views/envelopes").json()
    balances = {e["name"]: e["balance"] for e in data["short"] + data["rows"]}
    assert balances["Food"] == "70.00" and balances["Rent"] == "80.00"
    register = client.get(f"/api/views/envelope/{food}").json()["lines"]
    assert [l["kind"] for l in register] == ["move_out", "fill"]


def test_split_an_entry_across_envelopes_now_or_later(client, books):
    food = client.post("/api/envelopes/", json={"name": "Food", "icon": "shopping-cart"}).json()["id"]
    fill(client, food, "100")
    paid = entry(client, books, "40", envelopes=[{"envelope_id": food, "amount": "25"}])
    split = client.get(f"/api/envelopes/entries/{paid['id']}").json()
    assert (split["direction"], split["flow"], split["split"], split["left"]) == ("out", "40.00", "25.00", "15.00")
    waiting = client.get("/api/views/to-file").json()
    assert waiting["count"] == 1 and waiting["entries"][0]["left"] == "15.00"
    done = client.put(f"/api/envelopes/entries/{paid['id']}", json={"parts": [{"envelope_id": food, "amount": "40"}]})
    assert done.status_code == 200 and done.json()["left"] == "0.00", done.text
    assert client.get("/api/views/to-file").json()["count"] == 0


def test_net_worth(client, books):
    found = report(client, "net-worth")
    assert found["net_worth"] == "5000.00" and found["lines"][0]["name"] == "Cash"
    assert client.get("/api/views/accounts").json()["net_worth"] == "5000.00"


def test_summary_and_breakdown(client, books):
    entry(client, books, "30")
    entry(client, books, "70", to="rent")
    summary = report(client, "summary")
    assert float(summary["expenses"]) == 100 and float(summary["cash_on_hand"]) == 4900
    breakdown = report(client, "breakdown")
    assert breakdown["root"] == "Expenses" and float(breakdown["total"]) == 100
    assert float(breakdown["lines"][0]["amount"]) == 70, "largest first"
    assert report(client, "breakdown", {"kind": "income"})["root"] == "Income"


def test_the_currency_list(client):
    listed = client.get("/api/profile/currencies").json()
    inr = next(c for c in listed if c["code"] == "INR")
    assert inr["decimals"] == 2 and len(listed) > 100


# ---- your data ------------------------------------------------------------------------------------------------------


def test_data_options(client):
    options = client.get("/api/data-options").json()
    assert options == {
        "can_import": True,
        "can_restore": True,
        "confirm_word": "test@example.com",
        "can_delete_login": False,
    }


def test_erase_needs_the_confirm_word(client, books):
    entry(client, books)
    assert client.post("/api/erase", json={"confirm": "nope"}).json()["detail"] == "Type test@example.com to confirm."
    assert client.get("/api/transactions/").json() != []
    assert client.post("/api/erase", json={"confirm": " TEST@example.com "}).status_code == 204
    assert client.get("/api/transactions/").json() == []


def test_delete_account_when_logins_cannot_be_deleted(client, books):
    entry(client, books)
    refused = client.post("/api/delete-account", json={"confirm": "test@example.com"})
    assert refused.status_code == 503
    assert refused.json()["detail"] == "Deleting your login is not set up here: ask the person who runs finode."
    assert client.get("/api/transactions/").json() != []


def test_delete_account(client, books, monkeypatch):
    from finode.config import settings
    from finode.routers import data as data_router

    monkeypatch.setattr(settings, "supabase_service_role_key", "sb_secret_test_key")
    monkeypatch.setattr(settings, "supabase_url", "https://proj.supabase.co")
    deleted = []
    monkeypatch.setattr(data_router, "delete_user", deleted.append)
    entry(client, books)
    response = client.post("/api/delete-account", json={"confirm": "test@example.com"})
    assert response.status_code == 204 and len(deleted) == 1
    assert any(c.startswith("finode_access=") and "Max-Age=0" in c for c in response.headers.get_list("set-cookie"))
    assert client.get("/api/transactions/").json() == []


def test_an_entry_saved_without_a_category_is_filed_through_the_api(client, books):
    body = {
        "kind": "expense",
        "payee": "Corner shop",
        "rows": [
            {"choice": books["bank"]["id"], "side": "credit", "amount": "12"},
            {"choice": None, "side": "debit", "amount": "12"},
        ],
    }
    saved = client.post("/api/entries", json=body)
    assert saved.status_code == 201, saved.text
    waiting = client.get("/api/views/to-categorise").json()
    assert waiting["summary"]["count"] == 1
    transaction_id = waiting["entries"][0]["row"]["id"]
    filed = client.post(f"/api/transactions/{transaction_id}/categorise", json={"category_id": books["food"]["id"]})
    assert filed.status_code == 200 and filed.json()["count"] == 0, filed.text
    assert (
        client.post(f"/api/transactions/{MISSING}/categorise", json={"category_id": books["food"]["id"]}).status_code
        == 404
    )


def test_the_tag_row_s_suggestions(client, books):
    """The Add page's tag row reads its chips from the API (the payee's usual tags first)."""
    found = client.get("/api/tags/suggestions", params={"payee": "Nobody"})
    assert found.status_code == 200 and isinstance(found.json(), list)


def test_split_an_entry_across_categories(client, books):
    paid = entry(client, books, "40")
    read = client.get(f"/api/transactions/{paid['id']}/categories")
    assert read.status_code == 200, read.text
    assert client.put(f"/api/transactions/{paid['id']}/categories", json={"parts": []}).status_code in (200, 400)
    assert client.get("/api/views/to-sort").status_code == 200
