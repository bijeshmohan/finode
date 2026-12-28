"""The finode app's Split and quick-add through the API: a bill or an income shared with contacts saved with
/api/entries, the form's view of it (and of several lines), the share preview, and where a new account or category can
go."""

from tests.api.test_api_entries import entry, made
from tests.books import category, new_envelope, post_account
from tests.contacts.sharing import sharing
from tests.guards.test_isolation import B_USER, signed_in_as
from tests.svc import services


def form_view(client, **params):
    response = client.get("/api/views/entry-form", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def shared_bill(bank, food, ada, total="900", **share):
    return {
        "kind": "expense",
        "payee": "Dinner",
        "total": total,
        "rows": [
            {"choice": bank["id"], "side": "credit", "amount": total},
            {"choice": food["id"], "side": "debit", "amount": total},
        ],
        "share": {
            "kind": "expense",
            "contacts": [{"contact_id": ada["id"]}],
            **share,
        },
    }


def owed(client, contact):
    got = client.get(f"/api/contacts/{contact['id']}").json()
    return got["receivable"], got["payable"]


def test_a_bill_shared_through_the_api(client, session, root_accounts):
    bank, food, ada = made(client, root_accounts)
    saved = client.post("/api/entries", json=shared_bill(bank, food, ada))
    assert saved.status_code == 201, saved.text
    assert saved.json()["recorded"] == "expense-shared"
    assert owed(client, ada) == ("450.00", "0.00")
    assert services(session).reports.trial_balance().balanced


def test_an_income_shared_through_the_api(client, session, root_accounts):
    bank, _, ada = made(client, root_accounts)
    rent = category(client, "Rent", "income")
    saved = client.post(
        "/api/entries",
        json={
            "kind": "income",
            "payee": "Rent, Flat 4B",
            "total": "10000",
            "share": {
                "kind": "income",
                "category_id": rent["id"],
                "account_id": bank["id"],
                "contacts": [{"contact_id": ada["id"], "theirs": "4000"}],
            },
        },
    )
    assert saved.status_code == 201, saved.text
    assert saved.json()["recorded"] == "income-shared"
    assert owed(client, ada) == ("0.00", "4000.00")
    assert services(session).reports.trial_balance().balanced


def test_a_shared_bill_edited_through_the_api(client, session, root_accounts):
    bank, food, ada = made(client, root_accounts)
    saved = client.post("/api/entries", json=entry(bank, food, "600")).json()
    changed = client.put(f"/api/entries/{saved['transaction_id']}", json=shared_bill(bank, food, ada, "600"))
    assert changed.status_code == 200, changed.text
    assert owed(client, ada) == ("300.00", "0.00")
    back = client.put(f"/api/entries/{saved['transaction_id']}", json=entry(bank, food, "600"))
    assert back.status_code == 200, back.text
    assert owed(client, ada) == ("0.00", "0.00")
    assert services(session).reports.trial_balance().balanced


def test_a_conflict_is_409_and_a_stranger_is_404(client, root_accounts):
    bank, food, ada = made(client, root_accounts)
    saved = client.post("/api/entries", json=shared_bill(bank, food, ada)).json()
    paid = client.post(
        f"/api/contacts/{ada['id']}/settlements",
        json={"direction": "received", "amount": "450", "account_id": bank["id"]},
    )
    assert paid.status_code == 201, paid.text
    refused = client.put(f"/api/entries/{saved['transaction_id']}", json=entry(bank, food, "900"))
    assert refused.status_code == 409, refused.text
    with signed_in_as(B_USER):
        stranger = client.post("/api/entries", json=shared_bill(bank, food, ada))
    assert stranger.status_code == 404, stranger.text


def test_the_form_view_of_a_shared_bill(client, root_accounts):
    bank, food, ada = made(client, root_accounts)
    body = shared_bill(bank, food, ada, "1000", method="percentage", self_value="60")
    body["share"]["contacts"] = [{"contact_id": ada["id"], "value": "40"}]
    saved = client.post("/api/entries", json=body).json()
    seen = form_view(client, transaction_id=saved["transaction_id"])
    assert (seen["mode"], seen["kind"], seen["total"]) == ("split", "expense", "1000.00")
    share = seen["expense_share"]
    assert share["method"] == "percentage"
    assert [(r["choice"], r["amount"]) for r in seen["from_rows"]] == [(bank["id"], "1000.00")]
    assert [(r["choice"], r["amount"]) for r in seen["to_rows"]] == [(food["id"], "600.00")], "your own share"
    assert [p["contact_id"] for p in share["contacts"]] == [ada["id"]]
    assert seen["contacts"] == [{"id": ada["id"], "name": "Ada"}]
    assert "simple" not in seen


def test_the_form_view_of_several_lines(client, root_accounts):
    bank, food, _ = made(client, root_accounts)
    rent = category(client, "Rent")
    saved = client.post(
        "/api/entries",
        json={
            "kind": "expense",
            "date": "2026-11-01",
            "rows": [
                {"choice": bank["id"], "side": "credit", "amount": "100", "posted_on": "2026-11-03"},
                {"choice": food["id"], "side": "debit", "amount": "60"},
                {"choice": rent["id"], "side": "debit", "amount": "40"},
            ],
        },
    ).json()
    seen = form_view(client, transaction_id=saved["transaction_id"])
    assert seen["mode"] == "simple"
    assert sorted((r["choice"], r["amount"]) for r in seen["to_rows"]) == sorted(
        [(food["id"], "60.00"), (rent["id"], "40.00")]
    )
    assert seen["from_rows"][0]["posted_on"] == "2026-11-03"


def test_split_with_a_contact_starts_ticked(client, root_accounts):
    _, _, ada = made(client, root_accounts)
    seen = form_view(client, mode="split", **{"with": ada["id"]})
    assert (seen["mode"], seen["kind"]) == ("split", "expense")
    assert [p["contact_id"] for p in seen["expense_share"]["contacts"]] == [ada["id"]]
    assert form_view(client)["mode"] == "simple"


def test_a_new_account_from_the_pickers_is_one_of_the_types(client):
    seen = form_view(client)
    assert [(t["key"], t["name"], t["root"]) for t in seen["account_types"]] == [
        ("assets.cash", "Cash", "Assets"),
        ("liabilities.cards", "Credit", "Liabilities"),
        ("assets.investment", "Reserve", "Assets"),
        ("liabilities.loan", "Loan", "Liabilities"),
    ]
    assert "category_parents" not in form_view(client), "categories are flat: a new one goes nowhere in particular"


def test_the_share_preview(client, root_accounts):
    bank, food, ada = made(client, root_accounts)
    seen = client.post("/api/views/entry-share-preview", json=shared_bill(bank, food, ada))
    assert seen.status_code == 200, seen.text
    got = seen.json()
    assert got["kind"] == "expense" and got["income"] is None
    assert [(o["name"], o["direction"], o["amount"]) for o in got["expense"]["owed"]] == [
        ("Ada", "receivable", "450.00")
    ]


def test_the_share_preview_says_what_is_wrong(client, root_accounts):
    bank, food, ada = made(client, root_accounts)
    body = shared_bill(bank, food, ada, contacts=[])
    refused = client.post("/api/views/entry-share-preview", json=body)
    assert (refused.status_code, refused.json()["detail"]) == (400, "choose who shares it!")
    with signed_in_as(B_USER):
        stranger = client.post("/api/views/entry-share-preview", json=shared_bill(bank, food, ada))
    assert (stranger.status_code, stranger.json()["detail"]) == (404, "contact not found!")


def test_a_split_records_the_bill_as_typed(client, root_accounts):
    bank, food, ada = made(client, root_accounts)
    saved = client.post("/api/entries", json=shared_bill(bank, food, ada, split_method="equal"))
    assert saved.status_code == 201, saved.text
    assert owed(client, ada) == ("450.00", "0.00"), "450 from each"
    found = sharing(client).all()
    assert [(b["description"], b["total_amount"], b["split_method"]) for b in found] == [("Dinner", "900.00", "equal")]


def test_a_bill_paid_from_two_accounts_is_split_and_sorted_on_its_page(client, session, root_accounts):
    """2026-12-22: the bill leaves each account it was paid from, each contact owes their share, and only your own share
    is split across categories and envelopes, on the entry's page."""
    bank, food, ada = made(client, root_accounts)
    card = post_account(client, {"name": "Visa", "parent_id": root_accounts["Liabilities"]}).json()
    fun, envelope = category(client, "Fun"), new_envelope(client, "Weekend")
    body = shared_bill(bank, food, ada, "3000", contacts=[{"contact_id": ada["id"]}])
    body["date"] = "2026-11-02"
    body["rows"] = [
        {"choice": bank["id"], "side": "credit", "amount": "2000"},
        {"choice": card["id"], "side": "credit", "amount": "1000", "posted_on": "2026-11-04"},
    ]
    saved = client.post("/api/entries", json=body)
    assert saved.status_code == 201, saved.text
    entry_id = saved.json()["transaction_id"]
    waiting = [w["row"]["id"] for w in client.get("/api/views/to-sort").json()["entries"]]
    assert entry_id in waiting, "your share waits to be sorted"
    parts = [{"category_id": food["id"], "amount": "1000"}, {"category_id": fun["id"], "amount": "500"}]
    split = client.put(f"/api/transactions/{entry_id}/categories", json={"parts": parts})
    assert split.status_code == 200, split.text
    filed = client.put(
        f"/api/envelopes/entries/{entry_id}", json={"parts": [{"envelope_id": envelope["id"], "amount": "1500"}]}
    )
    assert filed.status_code == 200, filed.text
    page = client.get(f"/api/views/transactions/{entry_id}").json()
    assert (page["categories"]["total"], page["categories"]["editable"]) == ("1500.00", True)
    assert page["envelopes"]["flow"] == "1500.00"
    assert page["shared_with"] == {
        "your_share": "1500.00",
        "still_owed": "1500.00",
        "contacts": [
            {
                "contact_id": ada["id"],
                "name": "Ada",
                "share": "1500.00",
                "direction": "receivable",
                "outstanding": "1500.00",
                "settled_on": None,
            }
        ],
    }
    assert page["from_lines"][1]["posted_on"] == "2026-11-04"
    # An account's line says what stands behind it, so the page can draw and open it; a category's says nothing.
    line = page["from_lines"][0]
    assert (line["icon"], line["in_budget"], line["contact_id"]) == ("banknote", True, None)
    owed = next(x for x in page["to_lines"] if x["name"] == "Ada")
    assert (owed["icon"], owed["contact_id"]) == ("user", ada["id"])
    assert all(x["account_id"] is None for x in page["to_lines"] if x["name"] != "Ada")
    assert page["envelopes"]["parts"][0]["balance"] == "-1500.00", "nothing was filled: it is short by what it paid"

    # Changing how it is shared keeps the categories, in proportion; the envelopes hold no more than your share.
    body["share"] |= {"method": "exact", "self_value": "900", "contacts": [{"contact_id": ada["id"], "value": "2100"}]}
    changed = client.put(f"/api/entries/{entry_id}", json=body)
    assert changed.status_code == 200, changed.text
    page = client.get(f"/api/views/transactions/{entry_id}").json()
    assert {p["name"]: p["amount"] for p in page["categories"]["parts"]} == {"Food": "600.00", "Fun": "300.00"}
    assert [(p["name"], p["amount"]) for p in page["envelopes"]["parts"]] == [("Weekend", "900.00")]

    paid = client.post(
        f"/api/contacts/{ada['id']}/settlements",
        json={"direction": "received", "amount": "2100", "account_id": bank["id"], "date": "2026-11-09"},
    )
    assert paid.status_code == 201, paid.text
    shared = client.get(f"/api/views/transactions/{entry_id}").json()["shared_with"]
    assert shared["still_owed"] == "0.00"
    assert (shared["contacts"][0]["outstanding"], shared["contacts"][0]["settled_on"]) == ("0.00", "2026-11-09")
    assert services(session).reports.trial_balance().balanced


def test_the_accounts_must_add_up_to_the_bill(client, root_accounts):
    bank, food, ada = made(client, root_accounts)
    body = shared_bill(bank, food, ada)
    body["rows"][0]["amount"] = "800"
    refused = client.post("/api/entries", json=body)
    assert refused.status_code == 400 and "add up to 800.00, not the bill's 900" in refused.json()["detail"]
    body["rows"] = []
    refused = client.post("/api/entries", json=body)
    assert (refused.status_code, refused.json()["detail"]) == (400, "choose the account you paid from!")


def test_a_bill_a_friend_paid_part_of_is_read_and_reversed_not_edited(client, root_accounts):
    """One recorded before 2026-12-22, when that could be said."""
    bank, food, ada = made(client, root_accounts)
    old = sharing(client).old_bill(
        contact_id=ada["id"], total="600", paid="600", category_id=food["id"], account_id=bank["id"]
    )
    assert old["paid_by_others"] is True and owed(client, ada) == ("0.00", "300.00")
    assert form_view(client, transaction_id=old["transaction_id"])["contact_page"] == ada["id"]
    page = client.get(f"/api/views/transactions/{old['transaction_id']}").json()
    assert page["loan_like"] is False
    assert (page["shared_with"]["still_owed"], page["shared_with"]["contacts"][0]["direction"]) == ("0.00", "payable")
    gone = client.post(f"/api/contacts/{ada['id']}/entries/{old['transaction_id']}/reverse")
    assert gone.status_code in (200, 204), gone.text
    assert owed(client, ada) == ("0.00", "0.00")


def test_a_bill_paid_from_savings_outside_the_budget_is_shared_too(client, session, root_accounts):
    _, _, ada = made(client, root_accounts)
    fund = post_account(client, {"name": "Fund", "type": "assets.investment"}).json()
    body = {
        "kind": "expense",
        "payee": "Dinner",
        "total": "900",
        "rows": [{"choice": fund["id"], "side": "credit", "amount": "900"}],
        "share": {"kind": "expense", "contacts": [{"contact_id": ada["id"]}]},
    }
    saved = client.post("/api/entries", json=body)
    assert saved.status_code == 201, saved.text
    assert owed(client, ada) == ("450.00", "0.00")
    assert services(session).reports.trial_balance().balanced
