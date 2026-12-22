"""Budget categories on the ledger: a category is its own thing (no account stands behind it), every line of an entry says
what it was for, an expense or an income posts to the Expenses or Income account, and categories close, delete and merge
by their own rules."""

from decimal import Decimal
from uuid import UUID

import pytest
from sqlmodel import select

from finode.models.envelope import Envelope, Leg, Move
from finode.models.transaction import Posting
from finode.repositories import AccountRepository
from finode.repositories.category import CategoryRepository
from finode.schemas.category import CategoryCreate, CategoryUpdate
from tests.books import fill, leg, new_envelope, post_account
from tests.budget.test_budget import account
from tests.conftest import TEST_USER_ID
from tests.svc import services, uncategorised


def entry(client, lines, **extra):
    known = {c["id"] for c in client.get("/api/categories/", params={"include_closed": True}).json()}
    body = {
        "postings": [
            {("category_id" if a in known else "account_id"): a, "side": s, "amount": x}
            | ({"category_id": c} if c and a not in known else {})
            for a, s, x, c in lines
        ]
    }
    response = client.post("/api/transactions/", json={**body, **extra})
    return response


def categories(session):
    return {c.name: c for c in CategoryRepository(session, TEST_USER_ID).list()}


def lines(session, transaction_id):
    """The lines of an entry as {(account, side): category}: a line on a category is on its account, and names it."""
    found = {}
    for p in session.exec(select(Posting).where(Posting.transaction_id == UUID(transaction_id))).all():
        found[(p.account_id, p.side.value)] = p.category_id
    return found


def roots(client):
    return {a["name"]: UUID(a["id"]) for a in client.get("/api/accounts/").json() if a["parent_id"] is None}


@pytest.fixture
def books(client, root_accounts):
    bank = account(client, root_accounts, "Bank", "Assets", balance="100000")
    food = account(client, root_accounts, "Food", "Expenses")
    groceries = post_account(client, {"name": "Groceries", "parent_id": food["id"]}).json()
    emi = account(client, root_accounts, "EMI", "Expenses")
    salary = account(client, root_accounts, "Salary", "Income")
    return {
        "bank": bank,
        "food": food,
        "groceries": groceries,
        "emi": emi,
        "salary": salary,
        "roots": root_accounts,
    }


# ---- a category is an account under its root (2026-12-19) -------------------------------------


def test_a_category_is_an_account_one_level_under_its_root(client, session, books):
    got = categories(session)
    assert set(got) == {"Food", "Groceries", "EMI", "Salary", "Uncategorised"}, "each root reads as Uncategorised"
    assert got["Groceries"].id == UUID(books["groceries"]["id"])
    assert (got["Food"].kind, got["Salary"].kind) == ("expense", "income")
    under = {a.name: a.parent_id for a in AccountRepository(session, TEST_USER_ID).list()}
    assert under["Groceries"] == under["Food"] == roots(client)["Expenses"], "one flat list under the root"
    assert under["Salary"] == roots(client)["Income"]
    accounts = {a["name"] for a in client.get("/api/accounts/").json()}
    assert "Bank" in accounts and not accounts & {"Food", "Groceries", "EMI", "Salary"}, "the account list leaves them"


def test_renaming_and_closing_a_category(client, session, books):
    groceries = books["groceries"]["id"]
    client.patch(f"/api/categories/{groceries}", json={"name": "Supermarket", "details": "weekly"})
    got = categories(session)
    assert got["Supermarket"].details == "weekly"
    client.post(f"/api/categories/{groceries}/close")
    session.expire_all()
    assert categories(session)["Supermarket"].closed_on is not None
    client.post(f"/api/categories/{groceries}/reopen")
    session.expire_all()
    assert categories(session)["Supermarket"].closed_on is None


def test_deleting_an_unused_category_removes_it(client, session, books):
    made = account(client, books_roots(client), "Hobbies", "Expenses")
    assert "Hobbies" in categories(session)
    svc = services(session)
    assert svc.categories.delete(UUID(made["id"])).outcome == "deleted"
    session.expire_all()
    assert "Hobbies" not in categories(session)


def books_roots(client):
    return {a["name"]: a["id"] for a in client.get("/api/accounts/").json() if a["parent_id"] is None}


# ---- the lines of an entry ---------------------------------------------------------------------


def test_a_line_to_a_category_posts_to_expenses_and_carries_it(client, session, books):
    made = entry(
        client, [(books["groceries"]["id"], "debit", "400", None), (books["bank"]["id"], "credit", "400", None)]
    )
    assert made.status_code == 201, made.text
    got = lines(session, made.json()["id"])
    groceries = UUID(books["groceries"]["id"])
    assert got[(groceries, "debit")] == groceries, "the line is on the category's account"
    assert got[(UUID(books["bank"]["id"]), "credit")] is None
    assert [p["category_id"] for p in made.json()["postings"]] == [books["groceries"]["id"], None]
    assert made.json()["postings"][0]["account_id"] == str(roots(client)["Expenses"]), "shown on Expenses, as before"


def test_a_line_can_name_its_category_and_a_split_can_use_several(client, session, books):
    split = entry(
        client,
        [
            (books["emi"]["id"], "debit", "14120", None),
            (books["groceries"]["id"], "debit", "5157", None),
            (books["bank"]["id"], "credit", "19277", None),
        ],
    )
    assert split.status_code == 201, split.text
    spent = sorted(
        str(p.category_id)
        for p in session.exec(select(Posting).where(Posting.transaction_id == UUID(split.json()["id"]))).all()
        if p.category_id is not None
    )
    assert spent == sorted([books["emi"]["id"], books["groceries"]["id"]]), "each line says what it was for"


@pytest.mark.parametrize(
    ("which", "message"),
    [("unknown", "not found"), ("income_on_expenses", "cannot go on")],
)
def test_a_category_that_does_not_fit_the_line_is_refused(client, books, which, message):
    bad = {
        "unknown": (
            books["expenses"]["id"] if "expenses" in books else books["bank"]["id"],
            "00000000-0000-4000-8000-0000000000aa",
        ),
        "income_on_expenses": (str(roots(client)["Expenses"]), books["salary"]["id"]),
    }[which]
    response = client.post(
        "/api/transactions/",
        json={
            "postings": [
                {"account_id": bad[0], "category_id": bad[1], "side": "debit", "amount": "10"},
                leg(books["bank"], "credit", "10"),
            ]
        },
    )
    assert response.status_code == 400 and message in response.text


def test_a_closed_category_cannot_be_used_but_an_entry_that_already_has_it_can_be_edited(client, books):
    made = entry(
        client,
        [(books["emi"]["id"], "debit", "10", None), (books["bank"]["id"], "credit", "10", None)],
    )
    transaction_id = made.json()["id"]
    client.post(f"/api/categories/{books['emi']['id']}/close")
    refused = entry(
        client,
        [(books["emi"]["id"], "debit", "10", None), (books["bank"]["id"], "credit", "10", None)],
    )
    assert refused.status_code == 400
    again = client.patch(
        f"/api/transactions/{transaction_id}",
        json={
            "postings": [
                {"category_id": books["emi"]["id"], "side": "debit", "amount": "12"},
                leg(books["bank"], "credit", "12"),
            ]
        },
    )
    assert again.status_code == 200, again.text


# ---- deleting, merging and the plan ------------------------------------------------------------


def test_a_category_that_labels_entries_cannot_be_deleted_only_closed(client, session, books):
    entry(
        client,
        [(books["emi"]["id"], "debit", "10", None), (books["bank"]["id"], "credit", "10", None)],
    )
    svc = services(session)
    result = svc.categories.delete(UUID(books["emi"]["id"]))
    assert result.outcome == "closed" and result.category.closed_on is not None
    unused = svc.categories.create(CategoryCreate(name="Gifts", kind="expense", icon="tag"))
    assert svc.categories.delete(unused.id).outcome == "deleted"
    assert svc.categories.read(unused.id) is None


def test_merging_two_expense_categories_moves_lines_and_labels_and_leaves_envelopes_be(client, session, books):
    entry(client, [(books["emi"]["id"], "debit", "10", None), (books["bank"]["id"], "credit", "10", None)])
    spent = entry(client, [(books["emi"]["id"], "debit", "7", None), (books["bank"]["id"], "credit", "7", None)])
    envelope = new_envelope(client, "EMI")
    fill(client, envelope["id"], "500")
    result = services(session).categories.merge(UUID(books["emi"]["id"]), UUID(books["food"]["id"]))
    assert result.merged and result.plan_months_moved == 0
    session.expire_all()
    assert "EMI" not in categories(session)
    food = UUID(books["food"]["id"])
    assert {p.category_id for p in session.exec(select(Posting)).all()} <= {food, None}
    assert lines(session, spent.json()["id"])[(food, "debit")] == food
    legs = session.exec(
        select(Envelope.name, Leg.amount)
        .join(Leg, Leg.envelope_id == Envelope.id)
        .join(Move, Move.id == Leg.move_id)
        .where(Move.transaction_id == None)  # noqa: E711 (SQL's IS NULL)
    ).all()
    assert sorted(legs) == [("EMI", Decimal("500")), ("Unallocated", Decimal("-500"))], "envelopes are apart"
    assert envelope["name"] == "EMI"


# ---- the category service ----------------------------------------------------------------------


def test_the_category_service_makes_changes_closes_and_removes_categories(session, root_accounts):
    svc = services(session)
    svc.categories.create(CategoryCreate(name="Food", kind="expense", icon="tag"))
    dining = svc.categories.create(CategoryCreate(name="Dining", kind="expense", icon="tag"))
    assert dining.name == "Dining"
    with pytest.raises(ValueError, match="you already have a category called 'Dining'!"):
        svc.categories.create(CategoryCreate(name="dining", kind="expense", icon="tag"))  # taken (capitals aside)
    assert svc.categories.create(CategoryCreate(name="Dining", kind="income", icon="tag")).kind == "income", (
        "another kind"
    )
    renamed = svc.categories.update(dining.id, CategoryUpdate(name="Eating out"))
    assert renamed.name == "Eating out"
    assert svc.categories.close(dining.id).closed_on is not None
    assert [(c.kind, c.name) for c in svc.categories.list() if not c.system_key] == [
        ("income", "Dining"),
        ("expense", "Food"),
    ], "closed ones are left out"
    assert {c.name for c in svc.categories.list(include_closed=True)} == {
        "Food",
        "Eating out",
        "Dining",
        "Uncategorised",
    }
    assert svc.categories.reopen(dining.id).closed_on is None


def test_uncategorised_is_the_root_and_cannot_be_closed_or_renamed(client, session, root_accounts):
    svc = services(session)
    spending = uncategorised(session, "expense")
    assert spending.system_key == "uncategorised.expense" and spending.kind == "expense"
    assert spending.id == roots(client)["Expenses"], "the root's own lines are what waits"
    assert uncategorised(session, "income").id == roots(client)["Income"]
    with pytest.raises(ValueError, match="cannot be closed"):
        svc.categories.close(spending.id)
    with pytest.raises(ValueError, match="cannot be renamed"):
        svc.categories.update(spending.id, CategoryUpdate(name="Misc"))


def test_a_categories_list_is_sorted_by_kind_and_name(session, root_accounts):
    svc = services(session)
    for name, kind in (("Salary", "income"), ("Rent", "expense"), ("Food", "expense")):
        svc.categories.create(CategoryCreate(name=name, kind=kind, icon="tag"))
    assert [(c.kind, c.name) for c in svc.categories.list()] == [
        ("income", "Salary"),
        ("income", "Uncategorised"),
        ("expense", "Food"),
        ("expense", "Rent"),
        ("expense", "Uncategorised"),
    ]
    assert svc.categories.list(kind="income")[0].name == "Salary"
