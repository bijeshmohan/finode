"""Categories in backups, the ledger file and the CSV."""

import json
from uuid import UUID

import pytest

from finode.auth.identity import CurrentUser, require_authenticated_user
from finode.clock import local_today
from finode.main import app
from tests.books import leg
from tests.budget.test_budget import account, line
from tests.conftest import TEST_USER_ID
from tests.svc import month


def paid(client, bank, to, amount, category=None):
    """Money from the bank to `to` (the Expenses account itself, for spending), the line labelled with `category`."""
    posting = leg(to, "debit", amount) | ({"category_id": category["id"]} if category else {})
    response = client.post("/api/transactions/", json={"postings": [posting, leg(bank, "credit", amount)]})
    assert response.status_code == 201, response.text
    return response.json()


OTHER = UUID("00000000-0000-4000-8000-0000000000cc")


def as_user(user_id):
    app.dependency_overrides[require_authenticated_user] = lambda: CurrentUser(
        id=user_id, email="x@example.com", claims={}
    )


@pytest.fixture
def books(client, root_accounts):
    bank = account(client, root_accounts, "Bank", "Assets", balance="100000")
    loan = {"id": root_accounts["Expenses"]}  # spending lines post to Expenses and carry their category
    emi = account(client, root_accounts, "EMI", "Expenses")
    sip = account(client, root_accounts, "SIP", "Expenses")
    food = account(client, root_accounts, "Food", "Expenses")
    return {"bank": bank, "loan": loan, "emi": emi, "sip": sip, "food": food}


def restore(client, doc):
    return client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})


# ---- backup ------------------------------------------------------------------------------------


def test_a_backup_carries_the_category_of_each_line_and_restoring_gives_them_back(client, books):
    paid(client, books["bank"], books["loan"], "300", books["sip"])  # said SIP on purpose
    paid(client, books["bank"], books["food"], "40")
    paid(client, books["bank"], books["loan"], "15000", books["emi"])
    doc = client.get("/api/backup").json()
    assert doc["version"] == 10 and {c["name"] for c in doc["categories"]} >= {"SIP", "Food", "EMI"}
    labelled = [p for t in doc["transactions"] for p in t["postings"] if p["category"]]
    assert {p["category"] for p in labelled} == {books["sip"]["id"], books["food"]["id"], books["emi"]["id"]}
    try:
        as_user(OTHER)
        assert restore(client, doc).status_code == 200
        again = client.get("/api/backup").json()
        names = {c["id"]: c["name"] for c in again["categories"]}
        got = {names[p["category"]] for t in again["transactions"] for p in t["postings"] if p["category"]}
        assert got == {"SIP", "Food", "EMI"}
    finally:
        as_user(TEST_USER_ID)


def as_old_file(doc, version=3):
    """A backup as finode wrote it before categories stood alone: every category an Expenses or Income account, a line to
    one posting to it, and no list of categories."""
    roots = {a["name"]: a["id"] for a in doc["accounts"] if a["parent_id"] is None}
    root_of = {"expense": roots["Expenses"], "income": roots["Income"]}
    expenses = {v: k for k, v in root_of.items()}
    for c in doc.pop("categories"):
        doc["accounts"].append(
            {
                "id": c["id"],
                "parent_id": c.get("parent_id") or root_of[c["kind"]],
                "name": c["name"],
                "details": c["details"],
                "closed_on": c["closed_on"],
            }
        )
    for t in doc["transactions"]:
        for p in t["postings"]:
            if p["account"] in expenses:
                p["account"], p["category"] = p["category"], None
    doc.pop("envelopes", None)  # envelopes were spending categories, and an entry's split was its lines' categories
    for t in doc["transactions"]:
        t.pop("envelopes", None)
    doc["version"] = version
    return doc


def test_an_older_backup_with_categories_as_accounts_still_restores(client, books):
    paid(client, books["bank"], books["loan"], "700", books["emi"])
    paid(client, books["bank"], books["food"], "40")
    doc = as_old_file(client.get("/api/backup").json())
    first = local_today().replace(day=1).isoformat()
    doc["envelope_moves"] = [{"date": first, "to_category_id": books["food"]["id"], "amount": "100"}]
    try:
        as_user(OTHER)
        assert restore(client, doc).status_code == 200
        # Each spending category became an envelope, and what was spent from the first fill on came out of
        # the envelope its line named.
        assert line(month(client), "EMI")["activity"] == "700.00"
        food = line(month(client), "Food")
        assert (food["activity"], food["available"]) == ("40.00", "60.00")
    finally:
        as_user(TEST_USER_ID)


def test_a_closed_category_is_still_closed_after_a_restore(client, books, session):
    from finode.repositories.category import CategoryRepository

    client.post(f"/api/categories/{books['sip']['id']}/close")
    doc = client.get("/api/backup").json()
    try:
        as_user(OTHER)
        assert restore(client, doc).status_code == 200
        mine = CategoryRepository(session, OTHER).list()
        assert {c.name: c.closed_on is not None for c in mine}["SIP"] is True
    finally:
        as_user(TEST_USER_ID)


def test_a_backup_with_a_category_that_does_not_fit_is_refused(client, books):
    paid(client, books["bank"], books["food"], "40")
    doc = client.get("/api/backup").json()
    salary = {"id": "00000000-0000-4000-8000-0000000000e1", "name": "Salary", "kind": "income"}
    doc["categories"].append(salary)
    to_food = next(p for t in doc["transactions"] for p in t["postings"] if p["category"] == books["food"]["id"])
    to_food["category"] = salary["id"]  # an income category on a line to Expenses
    try:
        as_user(OTHER)
        refused = restore(client, doc)
        assert refused.status_code == 400 and "an income category on a line to Expenses" in refused.text
    finally:
        as_user(TEST_USER_ID)


# ---- the ledger file and the CSV ---------------------------------------------------------------


def test_an_older_files_label_on_a_loans_line_is_read_and_left_out(client, root_accounts):
    """A category is an account now, and crossing the budget's edge needs none (2026-12-19): an older export's
    `; category:` label on a loan's line is no reason to refuse the file."""
    text = "2026-10-01 EMI\n    Liabilities:Loan:Home  100.00  ; category: Nowhere\n    Assets:Cash:Bank  -100.00\n"
    done = client.post("/api/import", files={"file": ("a.ledger", text.encode())})
    assert done.status_code == 200, done.text
    assert "Nowhere" not in {c["name"] for c in client.get("/api/categories/").json()}
