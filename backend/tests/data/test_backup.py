"""The full backup: everything is in the file, and restoring it rebuilds the same books for another user."""

import json
from uuid import UUID

import pytest
from sqlmodel import select

from finode.auth.flows import FlowError
from finode.auth.identity import CurrentUser, require_authenticated_user
from finode.main import app
from finode.models.book import Book
from finode.routers import data as data_router
from finode.schemas.backup import BackupFile
from tests.books import fill, leg, new_envelope, post_account, split
from tests.conftest import TEST_USER_ID
from tests.contacts.sharing import sharing
from tests.svc import balanced

MISSING_ID = "00000000-0000-4000-8000-0000000000ff"
OTHER = UUID("00000000-0000-4000-8000-0000000000bb")
THIRD = UUID("00000000-0000-4000-8000-0000000000cd")


def acct(client, name, parent, **extra):
    response = post_account(client, {"name": name, "parent_id": parent, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def tx(client, postings, **extra):
    response = client.post("/api/transactions/", json={"postings": postings, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def line(account, side, amount, **extra):
    return leg(account, side, amount, **extra)


@pytest.fixture
def rich(client, root_accounts):
    """A ledger that uses every feature a backup has to carry."""
    client.patch("/api/profile/", json={"first_name": "Ada", "last_name": "L", "default_currency": "INR"})
    banks = acct(client, "Banks", root_accounts["Assets"])
    bank = acct(client, "HDFC", banks["id"], balance="50000", details="main account")
    old = acct(client, "Old Savings", banks["id"])
    card = acct(client, "Visa", root_accounts["Liabilities"], on_budget=True, statement_day=22, due_day=15)
    loan = client.post("/api/accounts/", json={"name": "Home Loan", "type": "liabilities.loan"}).json()
    fund = client.post("/api/accounts/", json={"name": "Index fund", "type": "assets.investment"}).json()
    food = acct(client, "Food", root_accounts["Expenses"])
    groceries = acct(client, "Groceries", food["id"])
    emi = acct(client, "EMI", root_accounts["Expenses"])
    for made, icon in ((groceries, "shopping-cart"), (emi, "landmark")):
        assert client.patch(f"/api/categories/{made['id']}", json={"icon": icon}).status_code == 200
    assert client.patch(f"/api/categories/{emi['id']}", json={"tint": "rose"}).status_code == 200
    salary = acct(client, "Salary", root_accounts["Income"])
    assert client.post(f"/api/accounts/{old['id']}/close").status_code == 200
    shop, home = new_envelope(client, "Shop"), new_envelope(client, "Home")
    assert client.patch(f"/api/envelopes/{home['id']}", json={"details": "the flat"}).status_code == 200
    spare = new_envelope(client, "Spare")
    assert client.post(f"/api/envelopes/{spare['id']}/close").status_code == 200

    dmart = tx(
        client,
        [line(groceries, "debit", "250"), line(card, "credit", "250")],
        date="2026-09-03",
        payee="DMart",
        tags=["weekly-shop", "food"],
        envelopes=split((shop, "250")),
    )
    tx(
        client,
        [line(card, "debit", "40"), line(groceries, "credit", "40")],
        date="2026-09-04",
        payee="DMart",
        related_id=dmart["id"],
        source="gmail",
        external_id="msg-9",
        source_url="https://mail.example.com/9",
        envelopes=split((shop, "40")),  # a refund, given back to the envelope
    )
    tx(client, [line(bank, "debit", "90000"), line(salary, "credit", "90000")], date="2026-09-01", payee="Employer")
    tx(
        client,
        [line(loan, "debit", "15000", category_id=emi["id"]), line(bank, "credit", "15000")],
        date="2026-09-05",
        payee="EMI",
        envelopes=split((home, "15000")),
    )
    tx(client, [line(fund, "debit", "500"), line(loan, "credit", "500")], date="2026-09-05", payee="Top-up")
    tx(
        client,
        [line(groceries, "debit", "100"), line(food, "debit", "50"), line(bank, "credit", "150")],
        date="2026-09-06",
        comment="split",
        envelopes=split((shop, "100")),  # the other 50 waits to be filed
    )

    client.post(
        "/api/transactions/",
        json={
            "date": "2026-07-01",
            "payee": "Milk",
            "tags": ["milk-run", "weekly-shop"],
            "postings": [line(groceries, "debit", "500"), line(bank, "credit", "500")],
        },
    )
    alice = client.post("/api/contacts/", json={"name": "Alice", "email": "a@example.com", "notes": "friend"}).json()
    bob = client.post("/api/contacts/", json={"name": "Bob"}).json()
    assert client.post(f"/api/contacts/{bob['id']}/archive").status_code == 200
    lent = client.post(
        f"/api/contacts/{alice['id']}/transfers",
        json={"direction": "sent", "purpose": "loan", "amount": "300", "account_id": bank["id"], "date": "2026-09-07"},
    )
    assert lent.status_code == 201, lent.text
    paid = client.post(
        f"/api/contacts/{alice['id']}/settlements",
        json={"direction": "received", "amount": "100", "account_id": bank["id"], "date": "2026-09-08"},
    )
    assert paid.status_code == 201, paid.text
    dinner = sharing(client).record(
        {
            "description": "Dinner",
            "total_amount": "900",
            "date": "2026-09-08",
            "category_id": groceries["id"],
            "participants": [{"is_self": True}, {"contact_id": alice["id"]}, {"contact_id": bob["id"]}],
            "payments": [{"account_id": bank["id"], "amount": "900"}],
        },
    )
    assert dinner.status_code == 400, "Bob is archived"
    assert client.post(f"/api/contacts/{bob['id']}/restore").status_code == 200
    dinner = sharing(client).record(
        {
            "description": "Dinner",
            "total_amount": "900",
            "date": "2026-09-08",
            "category_id": groceries["id"],
            "participants": [{"is_self": True}, {"contact_id": alice["id"]}, {"contact_id": bob["id"]}],
            "payments": [{"account_id": bank["id"], "amount": "900"}],
        },
    )
    assert dinner.status_code == 201, dinner.text
    trip = sharing(client).record(
        {
            "description": "Trip",
            "total_amount": "100",
            "split_method": "percentage",
            "participants": [
                {"is_self": True, "value": "60"},
                {"contact_id": alice["id"], "value": "40"},
            ],
            "payments": [{"account_id": bank["id"], "amount": "100"}],
        },
    )
    assert trip.status_code == 201, trip.text
    rent = client.post("/api/categories/", json={"name": "Rent", "kind": "income", "icon": "tag"}).json()
    shared_income = sharing(client).record_income(
        {
            "description": "Rent, Flat 4B",
            "total_amount": "1000",
            "date": "2026-09-09",
            "category_id": rent["id"],
            "theirs": [{"contact_id": alice["id"], "amount": "400"}],
            "deposits": [{"account_id": bank["id"], "amount": "1000"}],
        },
    )
    assert shared_income.status_code == 201, shared_income.text
    assert fill(client, shop["id"], "3000", "2026-09-01").status_code == 201
    assert fill(client, home["id"], "15000", "2026-09-01").status_code == 201
    moved = client.post(
        "/api/envelopes/moves",
        json={
            "date": "2026-09-02",
            "from_envelope_id": home["id"],
            "to_envelope_id": shop["id"],
            "amount": "500",
            "allow_short": True,
        },
    )
    assert moved.status_code == 201, moved.text
    paid_in = client.post(
        "/api/envelopes/moves",
        json={"date": "2026-09-03", "to_envelope_id": shop["id"], "amount": "250", "note": "payday"},
    )
    assert paid_in.status_code == 201, paid_in.text
    dues = client.get("/api/views/envelopes").json()["credit"]["envelope_id"]
    living_on_credit = client.post(
        "/api/envelopes/moves",
        json={
            "date": "2026-09-04",
            "from_envelope_id": dues,
            "to_envelope_id": shop["id"],
            "amount": "100",
            "allow_short": True,
        },
    )
    assert living_on_credit.status_code == 201, "Credit Dues names a move too (2026-12-23)"
    return {"bank": bank, "groceries": groceries}


def as_user(user_id):
    app.dependency_overrides[require_authenticated_user] = lambda: CurrentUser(id=user_id, email="x@example.com")


def canonical(doc: dict) -> dict:
    """A backup without ids and timestamps: accounts by path, everything pointing at them by path."""
    by_id = {a["id"]: a for a in doc["accounts"]}

    def path(account_id):
        names = []
        while account_id:
            names.append(by_id[account_id]["name"])
            account_id = by_id[account_id]["parent_id"]
        return ":".join(reversed(names))

    paths = {account_id: path(account_id) for account_id in by_id}
    cats = {c["id"]: c for c in doc["categories"]}
    for category_id, c in cats.items():
        group = cats.get(c.get("parent_id"))
        paths[category_id] = (
            ("Expenses" if c["kind"] == "expense" else "Income")
            + ":"
            + (f"{group['name']}:" if group else "")
            + c["name"]
        )
    envelopes = {e["id"]: e["name"] for e in doc["envelopes"]} | {doc.get("credit_envelope_id"): "Credit Dues"}
    entries = {t["id"]: (t["date"], t["payee"], t["comment"]) for t in doc["transactions"]}
    return {
        "profile": doc["profile"],
        "accounts": sorted(
            (
                paths[a["id"]],
                a["details"],
                a["closed_on"] is not None,
                a.get("statement_day"),
                a.get("due_day"),
            )
            for a in doc["accounts"]
        )
        + sorted(
            (paths[c["id"]], c["closed_on"] is not None, c["system_key"], c["icon"], c.get("tint"))
            for c in doc["categories"]
        ),
        "transactions": [
            (
                t["date"],
                t["payee"],
                t["comment"],
                t["created_via"],
                entries.get(t["related_id"]),
                (t["source"], t["external_id"], t["source_url"]),
                tuple(t["tags"]),
                sorted((paths[p["account"]], p["side"], p["amount"], paths.get(p["category"])) for p in t["postings"]),
                sorted((envelopes[e["envelope"]], e["amount"]) for e in t["envelopes"]),
            )
            for t in doc["transactions"]
        ],
        "allocations": sorted((a["month"], paths[a["category_id"]], a["amount"]) for a in doc["allocations"]),
        "envelopes": sorted((e["name"], e["details"], e["closed_on"] is not None) for e in doc["envelopes"]),
        "envelope_moves": sorted(
            (
                m["date"],
                envelopes.get(m["from_envelope_id"]),
                envelopes.get(m["to_envelope_id"]),
                m["amount"],
                m["note"],
            )
            for m in doc["envelope_moves"]
        ),
        "obligations": sorted(
            (o["amount"], o["source_type"], o["direction"], entries[o["transaction"]]) for o in doc["obligations"]
        ),
        "party": sorted((p["purpose"], p["direction"], entries[p["transaction"]]) for p in doc["party_transactions"]),
        "settlements": sorted(s["amount"] for s in doc["settlements"]),
        "shared_expenses": sorted(
            (
                e["description"],
                e["status"],
                e["split_method"],
                e["total_amount"],
                tuple(sorted((s["is_self"], s["share_amount"], s["share_value"]) for s in e["shares"])),
            )
            for e in doc["shared_expenses"]
        ),
        "contacts": sorted(
            (
                c["name"],
                c["email"],
                c["phone"],
                c["notes"],
                c["archived_at"] is not None,
                paths[c["receivable_account"]],
                paths[c["payable_account"]],
            )
            for c in doc["contacts"]
        ),
    }


def test_the_backup_has_everything(client, rich):
    response = client.get("/api/backup")
    assert (
        response.status_code == 200
        and 'attachment; filename="finode-backup-' in response.headers["content-disposition"]
    )
    doc = response.json()
    assert doc["format"] == "finode-backup" and doc["version"] == 10
    assert doc["profile"]["first_name"] == "Ada" and doc["profile"]["default_currency"] == "INR"
    names = {a["name"] for a in doc["accounts"]}
    assert {
        "Banks",
        "HDFC",
        "Old Savings",
        "Visa",
        "Home Loan",
        "Opening Balances",
        "Assets",
    } <= names
    assert {"Groceries", "EMI"} <= {c["name"] for c in doc["categories"]} and "Groceries" not in names
    assert any(a["closed_on"] for a in doc["accounts"])
    assert not any("on_budget" in a or "new_accounts_in_budget" in a for a in doc["accounts"]), "no budget flag"
    assert doc["allocations"] == [] and len(doc["envelope_moves"]) == 5, "the plan is fills now (2026-12-19)"
    assert {e["name"] for e in doc["envelopes"]} == {"Shop", "Home", "Spare"}, "envelopes stand apart (2026-12-19)"
    assert sum(len(t["envelopes"]) for t in doc["transactions"]) == 4
    assert set(doc) == {
        "format",
        "version",
        "exported_at",
        "profile",
        "book",
        "accounts",
        "categories",
        "contacts",
        "party_transactions",
        "obligations",
        "settlements",
        "shared_expenses",
        "transactions",
        "allocations",
        "envelopes",
        "credit_envelope_id",
        "envelope_moves",
    }, "no tokens or connected apps"
    assert not any("commodity" in a for a in doc["accounts"]) and not any(
        "value" in p for t in doc["transactions"] for p in t["postings"]
    )


def test_restoring_rebuilds_the_same_books_for_someone_else(client, rich):
    doc = client.get("/api/backup").json()
    try:
        as_user(OTHER)
        assert client.get("/api/backup").json()["transactions"] == []
        preview = client.post(
            "/api/restore", params={"dry_run": True}, files={"file": ("b.json", json.dumps(doc), "application/json")}
        )
        assert preview.status_code == 200 and preview.json()["transactions"] == len(doc["transactions"])
        assert client.get("/api/backup").json()["transactions"] == [], "a preview saves nothing"
        done = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert done.status_code == 200, done.text
        again = client.get("/api/backup").json()
        assert balanced(client)
    finally:
        as_user(TEST_USER_ID)
    assert canonical(again) == canonical(doc)
    # The new books work like the old ones: balances agree, ids are new.
    old_ids = {a["id"] for a in doc["accounts"] if a["parent_id"]}
    assert not old_ids & {a["id"] for a in again["accounts"] if a["parent_id"]}


def test_the_order_of_the_types_survives_a_backup_and_an_older_file_starts_in_the_starting_order(client, rich):
    mine = ["liabilities.loan", "liabilities.cards", "assets.cash", "assets.investment"]
    assert client.patch("/api/profile/", json={"account_type_order": mine}).status_code == 200
    doc = client.get("/api/backup").json()
    assert doc["profile"]["account_type_order"] == mine
    older = json.loads(json.dumps(doc))
    del older["profile"]["account_type_order"]
    try:
        for user, file, expected in (
            (OTHER, doc, mine),
            (THIRD, older, ["assets.cash", "liabilities.cards", "assets.investment", "liabilities.loan"]),
        ):
            as_user(user)
            done = client.post("/api/restore", files={"file": ("b.json", json.dumps(file), "application/json")})
            assert done.status_code == 200, done.text
            assert client.get("/api/profile/").json()["account_type_order"] == expected
    finally:
        as_user(TEST_USER_ID)


def test_a_backup_from_when_accounts_could_be_pinned_restores_without_the_pins(client, rich):
    doc = client.get("/api/backup").json()
    for account in doc["accounts"]:
        assert "pinned" not in account
        account["pinned"] = True
    try:
        as_user(OTHER)
        done = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert done.status_code == 200
        assert not any("pinned" in a for a in client.get("/api/accounts/").json())
    finally:
        as_user(TEST_USER_ID)


def test_an_older_backup_with_a_lock_and_hand_set_places_still_restores(client, rich):
    doc = client.get("/api/backup").json()
    doc["profile"]["locked_through"] = "2026-08-31"  # the period lock and the account order were removed (2026-10-25)
    for place, account in enumerate(doc["accounts"]):
        account["position"] = place
    try:
        as_user(OTHER)
        done = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert done.status_code == 200, done.text
        again = client.get("/api/backup").json()
        assert "locked_through" not in again["profile"] and not any("position" in a for a in again["accounts"]), (
            "read, never written"
        )
    finally:
        as_user(TEST_USER_ID)


def test_an_older_backup_with_build_and_earn_rows_restores_without_them(client, rich):
    """Files from when the Plan had Build and Earn carry plan rows for a fund and for an income account: the budget keeps
    only the expense categories' rows, and the flags the file carries are ignored."""
    doc = client.get("/api/backup").json()
    fund = next(a for a in doc["accounts"] if a["name"] == "Home Loan")
    salary = next(a for a in doc["accounts"] if a["name"] == "Assets" and a["parent_id"] is None)
    fund["saving"] = True
    doc["profile"].update(plan_build=True, plan_earn=True)
    for account in (fund, salary):
        doc["allocations"].append({"month": "2026-09-01", "category_id": account["id"], "amount": "700"})
    doc["targets"] = [
        {"account_id": fund["id"], "kind": "monthly", "amount": "700", "target_date": None, "weekday": None}
    ]  # a file from before targets were removed
    try:
        as_user(OTHER)
        done = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert done.status_code == 200, done.text
        again = client.get("/api/backup").json()
    finally:
        as_user(TEST_USER_ID)
    assert again["allocations"] == [] and "targets" not in again, "old targets are read and dropped"
    assert not any("saving" in a for a in again["accounts"]) and "plan_build" not in again["profile"]


def test_a_restore_is_only_for_an_empty_ledger(client, rich):
    doc = client.get("/api/backup").json()
    refused = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
    assert refused.status_code == 400 and "empty ledger" in str(refused.json()["detail"])


def test_with_the_password_a_backup_takes_the_place_of_the_books(client, rich, monkeypatch):
    """A phone that starts to sync, whose person keeps the phone's books and not the account's."""
    tried = []

    def sign_in(client_address, email, password):
        tried.append(password)
        if password != "right":
            raise FlowError("Invalid email or password.", 401)

    monkeypatch.setattr(data_router, "password_sign_in", sign_in)
    doc = client.get("/api/backup").json()
    epoch = client.get("/api/sync").json()["epoch"]
    account = {"name": "Till", "type": "assets.cash", "balance": "5"}
    assert client.post("/api/accounts/", json=account).status_code == 201

    def post(body, password):
        files = {"file": ("b.json", json.dumps(body), "application/json")}
        return client.post("/api/restore", files=files, data={"password": password})

    wrong = post(doc, "wrong")
    assert wrong.status_code == 403 and wrong.json()["detail"] == "Invalid email or password."
    unbalanced = json.loads(json.dumps(doc))
    unbalanced["transactions"][0]["postings"][0]["amount"] = "1"
    assert post(unbalanced, "right").status_code == 400
    assert "Till" in {a["name"] for a in client.get("/api/backup").json()["accounts"]}, "refused, and nothing went"
    assert client.get("/api/sync").json()["epoch"] == epoch

    assert post(doc, "right").status_code == 200
    again = client.get("/api/backup").json()
    assert {a["name"] for a in again["accounts"]} == {a["name"] for a in doc["accounts"]}
    assert len(again["transactions"]) == len(doc["transactions"]) and len(again["contacts"]) == len(doc["contacts"])
    assert client.get("/api/sync").json()["epoch"] != epoch, "the other phones start again"
    assert tried == ["wrong", "right", "right"]


def test_a_broken_file_is_refused_and_saves_nothing(client, rich):
    doc = client.get("/api/backup").json()
    try:
        as_user(OTHER)

        def post(body):
            return client.post(
                "/api/restore",
                files={"file": ("b.json", body if isinstance(body, str) else json.dumps(body), "application/json")},
            )

        assert post("not json").status_code == 400
        assert (
            post({"format": "other", "version": 1, "profile": {"default_currency": "INR"}, "accounts": []}).status_code
            == 400
        )
        wrong_version = {**doc, "version": 99}
        assert "version 99" in str(post(wrong_version).json())
        unbalanced = json.loads(json.dumps(doc))
        unbalanced["transactions"][0]["postings"][0]["amount"] = "1"
        refused = post(unbalanced)
        assert refused.status_code == 400 and "does not balance" in str(refused.json())
        missing = json.loads(json.dumps(doc))
        missing["transactions"][0]["postings"][0]["account"] = "00000000-0000-4000-8000-0000000000ff"
        assert "not in the file" in str(post(missing).json())
        cycle = json.loads(json.dumps(doc))
        banks = next(a for a in cycle["accounts"] if a["name"] == "Banks")
        hdfc = next(a for a in cycle["accounts"] if a["name"] == "HDFC")
        banks["parent_id"], hdfc["parent_id"] = hdfc["id"], banks["id"]
        assert post(cycle).status_code == 400
        after = client.get("/api/backup").json()
        assert after["transactions"] == [] and not [
            a for a in after["accounts"] if a["parent_id"] and not a.get("system_key")
        ], "nothing was saved (the four types are every contact's from the start)"
    finally:
        as_user(TEST_USER_ID)


def test_the_data_page_offers_restore_only_on_empty_books(client, rich):
    assert client.get("/api/data-options").json()["can_restore"] is False, "these books are not empty"
    assert client.get("/api/backup").headers["content-type"].startswith("application/json")


def test_restoring_previews_first_and_only_into_empty_books(client, rich):
    doc = client.get("/api/backup").json()
    files = {"file": ("b.json", json.dumps(doc), "application/json")}
    try:
        as_user(OTHER)
        assert client.get("/api/data-options").json()["can_restore"] is True
        preview = client.post("/api/restore", params={"dry_run": True}, files=files)
        assert preview.status_code == 200 and preview.json()["transactions"] == len(doc["transactions"])
        bad = client.post(
            "/api/restore", params={"dry_run": True}, files={"file": ("b.json", "nope", "application/json")}
        )
        assert bad.status_code == 400 and bad.json()["detail"], "not a backup: refused with its reason"
        assert client.post("/api/restore", files=files).status_code == 200
        again = client.post("/api/restore", files=files)
        assert again.status_code == 400 and "empty ledger" in str(again.json()["detail"])
    finally:
        as_user(TEST_USER_ID)


# ---- backups made before finode kept one currency (version 1) ---------------------------------------------------------


def as_version_1(doc: dict) -> dict:
    """What an older finode wrote: a currency per transaction, a worth per posting, a commodity per account."""
    old = json.loads(json.dumps(doc))
    old["version"] = 1
    old["commodities"], old["prices"] = [], []
    for a in old["accounts"]:
        a["commodity"] = "INR" if a["parent_id"] else None
    for t in old["transactions"]:
        t["currency"] = "INR"
        for p in t["postings"]:
            p["value"] = p["amount"]
    return old


def restore_as_other(client, doc):
    try:
        as_user(OTHER)
        return client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
    finally:
        as_user(TEST_USER_ID)


def test_an_old_single_currency_backup_still_restores(client, rich):
    doc = client.get("/api/backup").json()
    response = restore_as_other(client, as_version_1(doc))
    assert response.status_code == 200, response.text
    assert response.json()["transactions"] == len(doc["transactions"])


def test_an_older_backups_recurring_rules_are_left_out_and_counted(client, rich):
    """finode kept recurring transactions until 2026-12-22: a file from before restores, without them."""
    doc = client.get("/api/backup").json()
    old = json.loads(json.dumps(doc))
    bank = next(a["id"] for a in old["accounts"] if a["name"] == "HDFC")
    rule = {"id": MISSING_ID, "from_account": bank, "to_account": None, "amount": "5", "frequency": "monthly"}
    old["recurring"] = [rule]
    for t in old["transactions"]:
        t["recurring_id"], t["recurring_date"] = None, None
    old["transactions"][0]["recurring_id"], old["transactions"][0]["recurring_date"] = MISSING_ID, "2026-07-01"
    done = restore_as_other(client, old)
    assert done.status_code == 200, done.text
    assert done.json()["errors"] == [] and done.json()["recurring_left_out"] == 1
    try:
        as_user(OTHER)
        assert canonical(client.get("/api/backup").json()) == canonical(doc), "every entry came, the recorded one too"
        assert balanced(client)
    finally:
        as_user(TEST_USER_ID)


def test_an_old_backup_with_own_assets_or_prices_is_refused_and_explained(client, rich):
    old = as_version_1(client.get("/api/backup").json())
    old["commodities"] = [{"code": "BTC", "name": "Bitcoin", "kind": "crypto", "decimals": 8}]
    refused = restore_as_other(client, old)
    assert refused.status_code == 400 and "one currency" in str(refused.json())


def test_an_old_backup_in_another_currency_is_refused_and_explained(client, rich):
    old = as_version_1(client.get("/api/backup").json())
    old["transactions"][0]["currency"] = "USD"
    refused = restore_as_other(client, old)
    assert refused.status_code == 400 and "USD" in str(refused.json()) and "one currency" in str(refused.json())
    converting = as_version_1(client.get("/api/backup").json())
    converting["transactions"][0]["postings"][0]["value"] = "1"
    assert restore_as_other(client, converting).status_code == 400


def test_a_backup_carries_tags_and_a_restore_makes_them(client, rich):
    doc = client.get("/api/backup").json()
    tagged = [t for t in doc["transactions"] if t["tags"] and t["payee"] != "Milk"]
    assert tagged and sorted(tagged[0]["tags"]) == ["food", "weekly-shop"]
    try:
        as_user(OTHER)
        preview = client.post(
            "/api/restore", params={"dry_run": "true"}, files={"file": ("b.json", json.dumps(doc), "application/json")}
        )
        assert preview.json()["tags"] == 3
        assert (
            client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")}).status_code
            == 200
        )
        assert sorted(t["tag"] for t in client.get("/api/tags/").json()) == ["food", "milk-run", "weekly-shop"]
    finally:
        as_user(TEST_USER_ID)


def test_an_older_backup_with_tags_in_its_notes_restores_them_as_tags(client, rich):
    doc = client.get("/api/backup").json()
    doc["version"] = 2
    for t in doc["transactions"]:
        t.pop("tags")
        if t["payee"] == "DMart" and t["date"] == "2026-09-03":
            t["comment"] = "Weekly shop #Weekly-Shop #food and #1 is no tag"
    try:
        as_user(OTHER)
        done = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert done.status_code == 200, done.text
        entry = next(
            t for t in client.get("/api/transactions/").json() if t["payee"] == "DMart" and t["date"] == "2026-09-03"
        )
        assert entry["tags"] == ["food", "weekly-shop"] and entry["comment"] == "Weekly shop and #1 is no tag"
    finally:
        as_user(TEST_USER_ID)


def test_a_backup_with_a_bad_tag_is_refused(client, rich):
    doc = client.get("/api/backup").json()
    doc["transactions"][0]["tags"] = ["not valid!"]
    try:
        as_user(OTHER)
        refused = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert refused.status_code == 400 and "cannot be a tag" in refused.text
    finally:
        as_user(TEST_USER_ID)


def test_a_backup_from_before_goals_were_removed_restores_without_them(client, rich):
    doc = client.get("/api/backup").json()
    doc["goals"] = [{"name": "Emergency fund", "amount": "100000", "target_date": "2999-12-01", "allocations": []}]
    assert "goals" not in client.get("/api/backup").json(), "no longer written"
    body = BackupFile.model_validate(doc)
    assert not hasattr(body, "goals"), "no longer read"


def test_a_backup_carries_contacts_and_their_accounts(client, rich):
    doc = client.get("/api/backup").json()
    alice, bob = sorted(doc["contacts"], key=lambda c: c["name"])
    assert alice["email"] == "a@example.com" and alice["archived_at"] is None and bob["archived_at"] is None
    names = {a["id"]: a["name"] for a in doc["accounts"]}
    assert names[alice["receivable_account"]] == "Alice" == names[alice["payable_account"]]
    assert names[alice["receivable_outside_account"]] == "Alice (outside)", "every file calls them the same"
    contacts = {alice[k] for k in alice if k.endswith("_account")}
    written = [a for a in doc["accounts"] if a["id"] in contacts]
    roots = {a["id"] for a in doc["accounts"] if a["parent_id"] is None}
    assert len(written) == 4 and all(a["type"] is None and a["parent_id"] in roots for a in written)
    try:
        as_user(OTHER)
        done = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert done.status_code == 200 and done.json()["contacts"] == 2, done.text
        restored = {c["name"]: c for c in client.get("/api/contacts/", params={"include_archived": True}).json()}
        assert not restored["Bob"]["archived"] and not restored["Alice"]["archived"]
        due = client.get(f"/api/accounts/{restored['Alice']['receivable_account_id']}").json()
        assert due["name"] == "Alice" and float(due["balance"]) == 140, (
            "the debt came back with its account (what was evened out stays so, and her 40 of the trip)"
        )
        assert client.patch(f"/api/accounts/{due['id']}", json={"name": "x"}).status_code == 400, "still the contact's"
    finally:
        as_user(TEST_USER_ID)


def test_a_backup_before_contacts_restores_without_them(client, rich):
    doc = client.get("/api/backup").json()
    doc["version"] = 5
    # A file from before contacts has no accounts of a person's, nor entries with them.
    contacts = {
        c[role]
        for c in doc["contacts"]
        for role in ("receivable_account", "payable_account", "receivable_outside_account", "payable_outside_account")
    }
    for key in ("contacts", "party_transactions", "obligations", "settlements", "shared_expenses"):
        del doc[key]
    doc["accounts"] = [a for a in doc["accounts"] if a["id"] not in contacts]
    doc["transactions"] = [t for t in doc["transactions"] if not {p["account"] for p in t["postings"]} & contacts]
    kept = {t["id"] for t in doc["transactions"]}
    for t in doc["transactions"]:
        if t.get("related_id") not in kept:
            t["related_id"] = None
    try:
        as_user(OTHER)
        done = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert done.status_code == 200 and done.json()["contacts"] == 0, done.text
    finally:
        as_user(TEST_USER_ID)


def test_a_backup_with_a_broken_contact_is_refused(client, rich):
    doc = client.get("/api/backup").json()
    try:
        as_user(OTHER)

        def post(body):
            return client.post("/api/restore", files={"file": ("b.json", json.dumps(body), "application/json")})

        shared = json.loads(json.dumps(doc))
        shared["contacts"][1]["receivable_account"] = shared["contacts"][0]["receivable_account"]
        assert "needs its own account" in str(post(shared).json())
        wrong = json.loads(json.dumps(doc))
        wrong["contacts"][0]["payable_account"] = wrong["contacts"][0]["receivable_account"]
        assert "needs its own account under Liabilities" in str(post(wrong).json())
        twice = json.loads(json.dumps(doc))
        twice["contacts"][1]["name"] = twice["contacts"][0]["name"].upper()
        assert "appears twice" in str(post(twice).json())
        assert client.get("/api/contacts/").json() == [], "nothing was saved"
    finally:
        as_user(TEST_USER_ID)


def test_a_backup_with_broken_contact_activity_is_refused(client, rich):
    doc = client.get("/api/backup").json()
    try:
        as_user(OTHER)

        def post(body):
            return client.post("/api/restore", files={"file": ("b.json", json.dumps(body), "application/json")})

        def change(edit):
            copy = json.loads(json.dumps(doc))
            edit(copy)
            return str(post(copy).json())

        assert "not in the file" in change(lambda d: d["party_transactions"][0].update(contact=MISSING_ID))
        assert "not in the file" in change(lambda d: d["obligations"][0].update(transaction=MISSING_ID))
        assert "appears twice" in change(lambda d: d["obligations"].append(d["obligations"][0]))
        assert "clears more than was owed" in change(
            lambda d: d["settlements"].append(
                {
                    "obligation": d["obligations"][0]["id"],
                    "transaction": d["obligations"][0]["transaction"],
                    "amount": "99999",
                }
            )
        )
        assert "is not sound" in change(
            lambda d: next(e for e in d["shared_expenses"] if e["status"] == "confirmed").update(status="draft")
        )
        assert "is not sound" in change(lambda d: d["shared_expenses"][0]["shares"][0].update(contact=MISSING_ID))
        assert client.get("/api/contacts/").json() == [], "nothing was saved"
    finally:
        as_user(TEST_USER_ID)


def _restore_as_other(client, doc):
    try:
        as_user(OTHER)
        response = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        icons = {c["name"]: c["icon"] for c in client.get("/api/categories/", params={"include_closed": True}).json()}
    finally:
        as_user(TEST_USER_ID)
    return response, icons


def test_the_backup_keeps_category_icons(client, rich):
    doc = client.get("/api/backup").json()
    assert doc["version"] == 10
    assert {c["name"]: c["icon"] for c in doc["categories"]}["Groceries"] == "shopping-cart"


def test_the_backup_keeps_a_categorys_colour_and_drops_an_unknown_one(client, rich):
    doc = client.get("/api/backup").json()
    assert {c["name"]: c.get("tint") for c in doc["categories"]}["EMI"] == "rose"
    for c in doc["categories"]:
        if c["name"] == "Groceries":
            c["tint"] = "neon"
    try:
        as_user(OTHER)
        response = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert response.status_code == 200, response.text
        tints = {c["name"]: c["tint"] for c in client.get("/api/categories/", params={"include_closed": True}).json()}
    finally:
        as_user(TEST_USER_ID)
    assert tints["EMI"] == "rose" and tints["Groceries"] is None


def test_a_backup_from_when_envelopes_had_icons_restores_without_them(client, rich):
    doc = client.get("/api/backup").json()
    assert doc["envelopes"] and not any({"icon", "tint"} & set(e) for e in doc["envelopes"])
    for e in doc["envelopes"]:
        e |= {"icon": "house", "tint": "rose"}
    response, _ = _restore_as_other(client, doc)
    assert response.status_code == 200, response.text


def test_old_backup_gets_default_icons(client, rich):
    doc = client.get("/api/backup").json()
    doc["version"] = 7
    for c in doc["categories"]:
        del c["icon"]
    response, icons = _restore_as_other(client, doc)
    assert response.status_code == 200, response.text
    assert icons["Groceries"] == "tag" and icons["EMI"] == "tag"
    assert all(icon == "circle-dashed" for name, icon in icons.items() if name.startswith("Uncategorised"))


def test_v8_unknown_icon_is_refused(client, rich):
    doc = client.get("/api/backup").json()
    next(c for c in doc["categories"] if c["name"] == "Groceries")["icon"] = "rocket"
    response, icons = _restore_as_other(client, doc)
    assert response.status_code == 400
    assert "Groceries" in response.text and "'rocket' is not one of finode's category icons" in response.text
    assert set(icons) <= {"Uncategorised"}, "nothing was restored (the roots read as Uncategorised)"


def test_the_backup_carries_the_books_name_and_an_older_file_keeps_the_persons_own(client, session, rich):
    def book_of(user_id: UUID) -> Book:
        return session.exec(select(Book).where(Book.user_id == user_id)).one()

    mine = book_of(TEST_USER_ID)
    mine.name = "Household"
    session.add(mine)
    session.commit()
    file = client.get("/api/backup").json()
    assert file["book"] == {"name": "Household"}
    for user, data, name in (
        (UUID(int=21), file, "Household"),
        (UUID(int=22), {k: v for k, v in file.items() if k != "book"}, "My book"),
    ):
        app.dependency_overrides[require_authenticated_user] = lambda user=user: CurrentUser(
            id=user, email="x@example.com"
        )
        done = client.post("/api/restore", files={"file": ("b.json", json.dumps(data), "application/json")})
        assert done.status_code == 200, done.text
        assert book_of(user).name == name
