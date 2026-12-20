"""The categories in the JSON API and in the assistants' tools."""

import pytest

from tests.books import leg, post_account
from tests.budget.test_budget import account
from tests.conftest import TEST_USER_ID
from tests.mcputil import ToolFailed, make_token, mcp_client, payload, running_app

MISSING = "00000000-0000-4000-8000-0000000000aa"


@pytest.fixture
def books(client, root_accounts):
    bank = account(client, root_accounts, "Bank", "Assets", balance="100000")
    loan = account(client, root_accounts, "Home Loan", "Liabilities", on_budget=False)
    food = account(client, root_accounts, "Food", "Expenses")
    groceries = post_account(client, {"name": "Groceries", "parent_id": food["id"]}).json()
    emi = account(client, root_accounts, "EMI", "Expenses")
    salary = account(client, root_accounts, "Salary", "Income")
    return {"bank": bank, "loan": loan, "food": food, "groceries": groceries, "emi": emi, "salary": salary}


# ---- the JSON API ------------------------------------------------------------------------------


def test_the_list_has_every_category_with_its_kind(client, books):
    got = {c["name"]: c for c in client.get("/api/categories/").json()}
    assert set(got) == {"Food", "Groceries", "EMI", "Salary", "Uncategorised"}, "each root reads as Uncategorised"
    assert got["Food"]["id"] == books["food"]["id"] and not {"parent_id", "path"} & set(got["Food"])
    assert (got["Food"]["kind"], got["Salary"]["kind"]) == ("expense", "income")
    assert [c["name"] for c in client.get("/api/categories/", params={"kind": "income"}).json()] == [
        "Salary",
        "Uncategorised",
    ]


def test_a_category_is_made_changed_closed_and_removed(client, books):
    made = client.post("/api/categories/", json={"name": "Dining", "kind": "expense", "icon": "tag"})
    assert made.status_code == 201 and made.json()["name"] == "Dining"
    category_id = made.json()["id"]
    assert client.get(f"/api/categories/{category_id}").json()["name"] == "Dining"
    assert client.patch(f"/api/categories/{category_id}", json={"name": "Eating out"}).json()["name"] == "Eating out"
    assert client.post(f"/api/categories/{category_id}/close").json()["closed_on"]
    assert category_id not in [c["id"] for c in client.get("/api/categories/").json()]
    assert client.post(f"/api/categories/{category_id}/reopen").json()["closed_on"] is None
    gone = client.post(f"/api/categories/{category_id}/delete").json()
    assert gone["outcome"] == "deleted" and client.get(f"/api/categories/{category_id}").status_code == 404


def test_a_category_with_history_is_closed_not_deleted(client, books):
    client.post(
        "/api/transactions/",
        json={
            "postings": [
                {"category_id": books["emi"]["id"], "side": "debit", "amount": "10"},
                leg(books["bank"], "credit", "10"),
            ]
        },
    )
    answer = client.post(f"/api/categories/{books['emi']['id']}/delete").json()
    assert answer["outcome"] == "closed" and answer["category"]["closed_on"]


def test_the_rules_of_names_apply(client, books):
    taken = client.post("/api/categories/", json={"name": "food", "kind": "expense", "icon": "tag"})
    assert taken.status_code == 400 and "you already have a category called 'Food'!" in taken.text
    assert client.post("/api/categories/", json={"name": "Food", "kind": "income", "icon": "tag"}).status_code == 201
    assert client.get(f"/api/categories/{MISSING}").status_code == 404
    assert client.post(f"/api/categories/{MISSING}/close").status_code == 404
    assert client.post(f"/api/categories/{MISSING}/delete").status_code == 404


def test_categories_merge_with_a_dry_run(client, books):
    client.post(
        "/api/transactions/",
        json={
            "postings": [
                leg(books["groceries"], "debit", "10"),
                leg(books["bank"], "credit", "10"),
            ]
        },
    )
    preview = client.post(
        f"/api/categories/{books['groceries']['id']}/merge",
        params={"dry_run": True},
        json={"into": books["emi"]["id"]},
    )
    assert preview.status_code == 200 and preview.json()["entries_moved"] == 1 and not preview.json()["merged"]
    assert client.get(f"/api/categories/{books['groceries']['id']}").status_code == 200
    done = client.post(f"/api/categories/{books['groceries']['id']}/merge", json={"into": books["emi"]["id"]})
    assert done.status_code == 200 and done.json()["merged"]
    assert client.get(f"/api/categories/{books['groceries']['id']}").status_code == 404


def test_a_line_may_name_only_its_category(client, books):
    made = client.post(
        "/api/transactions/",
        json={
            "postings": [
                {"category_id": books["groceries"]["id"], "side": "debit", "amount": "12"},
                leg(books["bank"], "credit", "12"),
            ]
        },
    )
    assert made.status_code == 201, made.text
    first = made.json()["postings"][0]
    expenses = next(a["id"] for a in client.get("/api/accounts/").json() if a["name"] == "Expenses")
    assert first["account_id"] == expenses and first["category_id"] == books["groceries"]["id"]
    neither = client.post(
        "/api/transactions/",
        json={
            "postings": [
                {"side": "debit", "amount": "1"},
                leg(books["bank"], "credit", "1"),
            ]
        },
    )
    assert neither.status_code == 422


def test_a_category_is_an_account_under_its_root(client, books):
    assert "category_id" not in client.get(f"/api/accounts/{books['bank']['id']}").json()
    emi = client.get(f"/api/accounts/{books['emi']['id']}")
    expenses = next(a["id"] for a in client.get("/api/accounts/").json() if a["name"] == "Expenses")
    assert emi.status_code == 200 and emi.json()["parent_id"] == expenses, "a category is an account (2026-12-19)"


# ---- the assistants' tools -------------------------------------------------------------------------


async def call(c, tool, **args):
    return payload(await c.call_tool(tool, args))


@pytest.mark.anyio
async def test_a_split_row_may_name_only_a_category_and_a_rule_may_carry_one(session, client, books):
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID, scope="write")) as c:
        saved = (
            await call(
                c,
                "record_split",
                postings=[
                    {"category": "Groceries", "side": "debit", "amount": "30"},
                    {"category": "EMI", "side": "debit", "amount": "70"},
                    {"account": "Bank", "side": "credit", "amount": "100"},
                ],
            )
        )["recorded"]
        assert {p.get("category") for p in saved["postings"]} == {"Groceries", "EMI", None}
        rule = (await call(c, "create_recurring", amount="500", from_account="Bank", to_account="EMI"))["created"]
        assert rule["id"]
        assert client.get("/api/recurring/").json()[0]["category_id"] == books["emi"]["id"]


@pytest.mark.anyio
async def test_making_a_category_needs_write_and_changing_one_needs_manage(session, client, books):
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID, scope="write")) as c:
        made = (await call(c, "create_category", name="Dining", kind="expense", icon="utensils"))["created"]
        assert made["name"] == "Dining" and made["kind"] == "expense"
        with pytest.raises(ToolFailed, match="not manage accounts, categories or tags"):
            await call(c, "update_category", category="Dining", name="Eating out")
    async with running_app(session), mcp_client(make_token(session, TEST_USER_ID, name="Manager", scope="manage")) as c:
        assert (await call(c, "update_category", category="Dining", name="Eating out"))["updated"][
            "name"
        ] == "Eating out"
        closed = await call(c, "close_category", category="Eating out")
        assert closed["closed"]["closed"]
        assert "closed" not in (await call(c, "reopen_category", category="Eating out"))["reopened"]
        preview = await call(c, "merge_categories", category="Eating out", into="Groceries", dry_run=True)
        assert preview["dry_run"] is True and preview["into"] == "Groceries"
        done = await call(c, "merge_categories", category="Eating out", into="Groceries")
        assert done["merged"] is True
        assert "Eating out" not in {x["name"] for x in (await call(c, "list_categories"))["categories"]}


def test_a_category_id_works_where_an_account_goes(client, books):
    """A category is an account (2026-12-19): a line may name it as its account."""
    made = client.post(
        "/api/transactions/",
        json={
            "postings": [
                {"account_id": books["groceries"]["id"], "side": "debit", "amount": "5"},
                {"account_id": books["bank"]["id"], "side": "credit", "amount": "5"},
            ]
        },
    )
    assert made.status_code == 201, made.text
    assert books["groceries"]["id"] in {p["category_id"] for p in made.json()["postings"]}
    found = client.get("/api/transactions/", params={"account_id": books["groceries"]["id"]})
    assert found.status_code == 200 and len(found.json()) == 1


def test_a_recurring_row_may_name_only_its_category(client, books):
    expenses = next(a["id"] for a in client.get("/api/accounts/").json() if a["name"] == "Expenses")
    made = client.post(
        "/api/recurring/",
        json={
            "postings": [
                {"category_id": books["groceries"]["id"], "side": "debit", "amount": "9"},
                {"account_id": books["bank"]["id"], "side": "credit", "amount": "9"},
            ],
            "start_date": "2999-01-01",
        },
    )
    assert made.status_code == 201, made.text
    rows = made.json()["postings"]
    assert {(r["account_id"], r["category_id"]) for r in rows} == {
        (expenses, books["groceries"]["id"]),
        (books["bank"]["id"], None),
    }


# Ported from test_web_quick_account.py (the old Add screen's quick-add sheet), step 10: the app's quick-add uses these
# same routes.


def test_a_name_is_needed_and_unique_among_its_kind_ignoring_case(client, books):
    assert client.post("/api/categories/", json={"name": "  ", "kind": "expense", "icon": "tag"}).status_code in (
        400,
        422,
    )
    assert client.post("/api/categories/", json={"name": "FOOD", "kind": "expense", "icon": "tag"}).status_code == 400
    assert client.post("/api/categories/", json={"name": "Food", "kind": "income", "icon": "tag"}).status_code == 201, (
        "the same name in the other kind is fine"
    )


def test_a_category_with_entries_can_still_gain_a_subcategory(client, books):
    spent = client.post(
        "/api/transactions/",
        json={"postings": [leg(books["food"], "debit", "1"), leg(books["bank"], "credit", "1")]},
    )
    assert spent.status_code == 201, spent.text
    inside = client.post(
        "/api/categories/", json={"name": "Snacks", "kind": "expense", "icon": "tag", "parent_id": books["food"]["id"]}
    )
    assert inside.status_code == 201, inside.text


def test_expenses_and_income_hold_categories_not_accounts(client):
    for kind in ("expenses", "income", "assets.investments", "liabilities.loans"):
        refused = client.post("/api/accounts/", json={"name": "x", "type": kind})
        assert refused.status_code == 422, kind
