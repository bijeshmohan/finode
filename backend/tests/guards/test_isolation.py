"""Isolation audit: nobody can see or change somebody else's books, whichever door they use.

Two contacts share one database. Person A has a complete ledger (every feature the app has); person B signs in
and tries everything against A's ids and names: every route that takes an id, every list and page, references
to A's accounts inside B's own requests, the assistants' tools, and doors without any sign-in. Nothing of A's may
come back, and A's books must be exactly as they were afterwards.

`test_every_route_is_covered` makes the audit grow with the app: a new route fails it until it is classified.
"""

import json
from contextlib import contextmanager
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from finode.auth.identity import CookieSession, CurrentUser, require_authenticated_user, require_cookie_session
from finode.dependencies import get_db_session
from finode.main import app
from finode.repositories.api_token import ApiTokenRepository
from finode.repositories.oauth_grant import OAuthGrantRepository
from finode.schemas.api_token import ApiTokenCreate
from finode.services.access.api_token import ApiTokenService
from finode.services.access.oauth_grant import OAuthGrantService
from tests.books import leg, post_account
from tests.conftest import TEST_USER_ID
from tests.data.test_backup import line, rich  # noqa: F401  (a ledger that uses every feature)
from tests.mcputil import ToolFailed, make_token, mcp_client, payload, running_app
from tests.routes import every_route
from tests.svc import envelopes, month, plain, report, services

B_USER = UUID("00000000-0000-4000-8000-0000000000b2")
MISSING = "00000000-0000-4000-8000-0000000000aa"

# What only A has: names and words that must never show up in anything B receives.
A_WORDS = [
    "Old Savings",
    "Visa",
    "Home Loan",
    "Employer",
    "Milk",
    "Ada L",
    "Laptop",
    "A-Assistant",
]

# Doors that need no sign-in, or have their own kind of sign-in (checked on their own).
PUBLIC = {
    ("GET", "/.well-known/oauth-protected-resource"),
    ("GET", "/.well-known/oauth-protected-resource/mcp"),
    ("DELETE", "/mcp"),
    ("GET", "/mcp"),
    ("HEAD", "/mcp"),
    ("POST", "/mcp"),  # bearer tokens, tested below
    ("GET", "/api/auth/options"),
    ("POST", "/api/crashes"),  # kept nowhere but the log, without who sent it
    ("GET", "/api/health"),
    ("GET", "/api/health/ready"),
    ("POST", "/api/auth/sign-in"),
    ("POST", "/api/auth/sign-up"),
    ("POST", "/api/auth/sign-up/confirm"),
    ("POST", "/api/auth/sign-up/code"),
    ("POST", "/api/auth/token/sign-up/confirm"),
    ("POST", "/api/auth/token/sign-up/code"),
    ("POST", "/api/auth/forgot"),
    ("POST", "/api/auth/reset"),
    ("POST", "/api/auth/sign-out"),
    ("POST", "/api/auth/token"),  # a native app's sign-in: answers the session it signs into, nothing stored
    ("POST", "/api/auth/sign-in/code"),  # takes the half-finished sign-in of the pending cookie
    ("POST", "/api/auth/reset/code"),
    ("POST", "/api/auth/token/code"),
    ("POST", "/api/auth/token/refresh"),
    ("POST", "/api/auth/token/sign-out"),  # ends the session whose own refresh token is sent
    ("POST", "/api/auth/token/sign-up"),  # a native app's sign-up: the new person's own session, as sign-up gives it
    ("GET", "/api/oauth/consent/{authorization_id}"),  # a Supabase authorization id of the signed-in user
    ("POST", "/api/oauth/consent/{authorization_id}"),
}

# Routes without an id in the path: what they list is scoped to whoever asks.
LISTS = {
    ("GET", "/api/auth/session"),
    ("GET", "/api/auth/two-step"),
    ("GET", "/api/assistants/"),
    ("GET", "/api/data-options"),
    ("GET", "/api/views/transactions"),
    ("GET", "/api/views/transaction-filters"),
    ("GET", "/api/views/home"),
    ("GET", "/api/views/entry-form"),
    ("GET", "/api/views/accounts"),
    ("GET", "/api/views/categories"),
    ("GET", "/api/views/account-form"),
    ("GET", "/api/views/category-form"),
    ("GET", "/api/views/envelopes"),
    ("GET", "/api/views/todo"),
    ("GET", "/api/views/to-sort"),
    ("GET", "/api/views/coming-up"),
    ("GET", "/api/views/contacts"),
    ("GET", "/api/views/related-entries"),
    ("GET", "/api/accounts/"),
    ("GET", "/api/categories/"),
    ("GET", "/api/contacts/"),
    ("GET", "/api/backup"),
    ("GET", "/api/export"),
    ("GET", "/api/profile/"),
    ("GET", "/api/transactions/"),
    ("GET", "/api/transactions/payee-defaults"),
    ("GET", "/api/transactions/payee-suggestions"),
    ("GET", "/api/accounts/closed"),
    ("GET", "/api/profile/currencies"),
    ("GET", "/api/transactions/payees"),
    ("GET", "/api/tags/"),
    ("GET", "/api/tags/suggestions"),
    ("GET", "/api/sync"),
}

# Routes that take A's ids or names inside the request: refused (see `test_b_cannot_use_a_s_things_in_requests`).
REFERENCES = {
    ("POST", "/api/accounts/"),
    ("POST", "/api/categories/"),
    ("POST", "/api/contacts/"),
    ("POST", "/api/import"),
    ("PATCH", "/api/profile/"),
    ("GET", "/api/views/opening-form"),
    ("POST", "/api/restore"),
    ("POST", "/api/transactions/"),
    ("POST", "/api/transactions/batch"),
    ("POST", "/api/assistants/tokens"),
    ("POST", "/api/entries"),
    ("POST", "/api/sync"),
    ("POST", "/api/views/entry-share-preview"),
    ("POST", "/api/envelopes/fill"),
    ("POST", "/api/envelopes/moves"),
    ("POST", "/api/envelopes/"),  # names only: a name like A's is B's own envelope
}


# Actions on the caller's own data (their whole account): they take no id, so B's use of them must leave A alone.
OWN_DATA = {
    ("POST", "/api/erase"),
    ("POST", "/api/delete-account"),
    # Their own sign-in, at Supabase, with their own token (tests/auth/test_two_step.py).
    ("POST", "/api/auth/two-step/start"),
    ("POST", "/api/auth/two-step/on"),
    ("POST", "/api/auth/two-step/off"),
    ("POST", "/api/auth/sign-out-others"),
}


def test_every_route_is_covered():
    """A route nobody classified is a route nobody audited: say what it does with other people's data."""
    unclassified = sorted(
        (m, p)
        for m, p in every_route()
        if "{" not in p
        and (m, p) not in PUBLIC
        and (m, p) not in LISTS
        and (m, p) not in REFERENCES
        and (m, p) not in OWN_DATA
    )
    assert not unclassified, (
        f"classify these routes in tests/guards/test_isolation.py (PUBLIC, LISTS or REFERENCES) and make sure the audit "
        f"exercises them: {unclassified}"
    )
    stale = sorted((PUBLIC | LISTS | REFERENCES | OWN_DATA) - every_route())
    assert not stale, f"these audited routes no longer exist: {stale}"


# ---- the world: A's complete ledger, B's small one ------------------------------------------------------------


def as_user(user_id: UUID):
    email = "test@example.com" if user_id == TEST_USER_ID else "x@example.com"  # as in tests/conftest.py
    user = CurrentUser(id=user_id, email=email)
    app.dependency_overrides[require_authenticated_user] = lambda: user
    app.dependency_overrides[require_cookie_session] = lambda: CookieSession(
        user=user, access_token="test-access-token"
    )


@contextmanager
def signed_in_as(user_id: UUID):
    as_user(user_id)
    try:
        yield
    finally:
        as_user(TEST_USER_ID)


class World:
    pass


@pytest.fixture
def world(client: TestClient, session, rich) -> World:
    w = World()
    client.patch("/api/profile/", json={"first_name": "Ada", "last_name": "L"})
    # More of A: an assistant token, a connected app, a deleted entry.
    w.token = ApiTokenService(ApiTokenRepository(session, TEST_USER_ID)).create(
        ApiTokenCreate(name="Laptop", scope="write")
    )
    w.grant = OAuthGrantService(OAuthGrantRepository(session, TEST_USER_ID)).allow("client-a", "A-Assistant", "write")
    spare = client.post(
        "/api/transactions/",
        json={
            "payee": "Employer",
            "postings": [line(rich["groceries"], "debit", "7"), line(rich["bank"], "credit", "7")],
        },
    ).json()
    client.delete(f"/api/transactions/{spare['id']}")
    doc = client.get("/api/backup").json()
    w.backup = doc
    w.categories = {c["name"]: c["id"] for c in doc["categories"]}
    w.accounts = {**{a["name"]: a["id"] for a in doc["accounts"]}, **w.categories}
    w.roots = [a["id"] for a in doc["accounts"] if a["parent_id"] is None]
    w.tags = sorted({name for t in doc["transactions"] for name in t.get("tags", [])})
    w.transaction_ids = [t["id"] for t in doc["transactions"]] + [spare["id"]]
    w.contact_ids = [c["id"] for c in doc["contacts"]]
    w.expense_ids = [e["id"] for e in doc["shared_expenses"]]
    w.obligation_ids = [o["id"] for o in doc["obligations"]]
    w.token_id, w.grant_id = str(w.token.id), str(w.grant.id)
    w.envelopes = {e["name"]: e["id"] for e in doc["envelopes"]}
    w.envelopes["Treats"] = client.post("/api/envelopes/", json={"name": "Treats"}).json()["id"]
    w.move_id = client.post(
        "/api/envelopes/moves", json={"to_envelope_id": w.envelopes["Treats"], "amount": "5"}
    ).json()["id"]
    w.markers = A_WORDS + [
        str(i)
        for i in (
            *w.accounts.values(),
            *w.envelopes.values(),
            *w.transaction_ids,
            *w.contact_ids,
            *w.expense_ids,
            *w.obligation_ids,
            w.token_id,
            w.grant_id,
            w.move_id,
        )
    ]
    # B has a small ledger of their own (and none of A's names).
    with signed_in_as(B_USER):
        roots = {a["name"]: a["id"] for a in client.get("/api/accounts/").json() if a["parent_id"] is None}
        w.b_roots = roots
        w.b_mine = post_account(client, {"name": "Mine", "parent_id": roots["Assets"], "balance": "700"}).json()
        w.b_bills = post_account(client, {"name": "Bills", "parent_id": roots["Expenses"]}).json()
        client.post(
            "/api/transactions/",
            json={
                "payee": "Power",
                "postings": [
                    leg(w.b_bills, "debit", "40"),
                    leg(w.b_mine, "credit", "40"),
                ],
            },
        )
        w.b_contact = client.post("/api/contacts/", json={"name": "Bea's friend"}).json()
        w.b_envelope = client.post("/api/envelopes/", json={"name": "Fun"}).json()["id"]
        w.b_backup = client.get("/api/backup").json()
    return w


def sans_time(doc: dict) -> dict:
    return {k: v for k, v in doc.items() if k != "exported_at"}


def books_of(client: TestClient, user_id: UUID) -> dict:
    with signed_in_as(user_id):
        return sans_time(client.get("/api/backup").json())


def leaked(world: World, text: str, sent: str = "") -> list[str]:
    """A's names and ids in a response, except ones the caller sent in the request (an error may repeat them)."""
    return [m for m in world.markers if m in text and m not in sent]


# ---- every route that takes an id ------------------------------------------------------------------------------

BAD_ANSWERS = {400, 403, 404, 405, 409, 422}


def id_routes() -> list[tuple[str, str]]:
    return sorted((m, p) for m, p in every_route() if "{" in p and (m, p) not in PUBLIC and m != "HEAD")


def candidates(world: World, name: str) -> list[str]:
    return {
        "account_id": [*world.accounts.values(), *world.roots],
        "category_id": list(world.categories.values()),
        "envelope_id": list(world.envelopes.values()),
        "contact_id": world.contact_ids,
        "transaction_id": world.transaction_ids,
        "token_id": [world.token_id],
        "grant_id": [world.grant_id],
        "name": world.tags,
    }[name]


def body_for(world: World, method: str, path: str) -> dict:
    """A valid-looking request, so a refusal comes from the ownership check and not from validation."""
    bills = world.b_bills["id"]
    bodies = {
        ("PATCH", "/api/accounts/{account_id}"): {"json": {"name": "hacked", "details": "hacked"}},
        ("PATCH", "/api/transactions/{transaction_id}"): {"json": {"payee": "hacked"}},
        ("POST", "/api/accounts/{account_id}/merge"): {"json": {"into": bills}},
        ("POST", "/api/categories/{category_id}/merge"): {"json": {"into": bills}},
        ("POST", "/api/envelopes/{envelope_id}/merge"): {"json": {"into": world.b_envelope}},
        ("PATCH", "/api/categories/{category_id}"): {"json": {"name": "hacked"}},
        ("PATCH", "/api/contacts/{contact_id}"): {"json": {"name": "hacked"}},
        ("PATCH", "/api/envelopes/{envelope_id}"): {"json": {"name": "hacked"}},
        ("PUT", "/api/envelopes/entries/{transaction_id}"): {"json": {"parts": []}},
        ("PUT", "/api/transactions/{transaction_id}/categories"): {"json": {"parts": []}},
        ("POST", "/api/assistants/tokens/{token_id}/access"): {"json": {"scope": "read"}},
        ("POST", "/api/assistants/apps/{grant_id}/access"): {"json": {"scope": "read"}},
    }
    return bodies.get((method, path), {"json": {}})


def test_nothing_of_a_is_reachable_by_id(client: TestClient, world: World):
    before_a = books_of(client, TEST_USER_ID)
    before_b = books_of(client, B_USER)
    problems: list[str] = []
    calls = 0
    with signed_in_as(B_USER):
        for method, template in id_routes():
            name = template.split("{")[1].split("}")[0].split(":")[0]
            for value in candidates(world, name):
                url = template.replace("{" + name + "}", value)
                response = client.request(method, url, **body_for(world, method, template), follow_redirects=False)
                calls += 1
                if response.status_code not in BAD_ANSWERS:
                    problems.append(f"{method} {url} -> {response.status_code}")
                echoed = response.text.replace(value, "")  # an error may repeat the id the caller sent
                if leaked(world, echoed):
                    problems.append(f"{method} {url} leaked {leaked(world, echoed)[:2]}")
    assert calls > 150, "the sweep must really run"
    assert not problems, problems[:10]
    assert books_of(client, TEST_USER_ID) == before_a, "A's books were changed"
    assert books_of(client, B_USER) == before_b, "B's own books changed too (a refused request did something)"


# ---- what lists and pages show ---------------------------------------------------------------------------------


def test_b_sees_only_b_in_every_list_and_page(client: TestClient, session, world: World):
    seen = 0
    with signed_in_as(B_USER):
        for _method, path in sorted(LISTS):
            response = client.get(path)
            assert response.status_code in (200, 404, 400), (path, response.status_code)
            assert not leaked(world, response.text), (path, leaked(world, response.text)[:3])
            seen += 1
        # The numbers are B's too: the same endpoints, read as data.
        theirs = services(session, B_USER)
        assert plain(theirs.reports.summary())["cash_on_hand"] == "660.00"
        trial = report(client, "trial-balance")
        assert trial["balanced"] and {a["account"] for a in trial["lines"]} <= {
            "Assets:Cash:Mine",
            "Expenses:Bills",
            "Equity:Opening Balances",
        }
        assert {a["name"] for a in client.get("/api/accounts/").json() if a["parent_id"] and not a["system_key"]} == {
            "Mine",
            "Opening Balances",
            "Bea's friend",
        }
        mine = {c["name"] for c in client.get("/api/categories/").json() if not c["system_key"]}
        assert mine == {"Bills"}, "only B's own (each root reads as Uncategorised)"
        assert sorted(t["payee"] for t in client.get("/api/transactions/").json() if t["payee"]) == [
            "Opening balance",
            "Power",
        ]
        assert [c["name"] for c in client.get("/api/contacts/", params={"include_archived": True}).json()] == [
            "Bea's friend"
        ]
        same_name = client.post("/api/contacts/", json={"name": "Alice"})
        assert same_name.status_code == 201, "names are unique per person, not across people"
        assert same_name.json()["id"] not in world.contact_ids
        assert client.get("/api/profile/").json()["first_name"] in (None, "")
        assert {l["name"] for l in month(client)["lines"]} <= {"Fun"}
        backup = client.get("/api/backup").json()
        assert backup["allocations"] == [] and backup["envelope_moves"] == []
        assert {e["name"] for e in envelopes(client)["envelopes"]} <= {"Fun"}
        assert "Power" in json.dumps(backup) and not leaked(world, json.dumps(backup))
    assert seen == len(LISTS)


# ---- A's things named inside B's own requests ---------------------------------------------------------------------


def test_b_cannot_use_a_s_things_in_requests(client: TestClient, world: World):
    a = world.accounts
    treats, b_envelope = world.envelopes["Treats"], world.b_envelope
    mine, bills = world.b_mine["id"], world.b_bills["id"]
    before_a = books_of(client, TEST_USER_ID)
    before_b = books_of(client, B_USER)
    refusals = []

    def refused(label: str, method: str, url: str, **kw):
        response = client.request(method, url, **kw)
        sent = json.dumps(kw, default=str) + url
        refusals.append(label)
        assert response.status_code in BAD_ANSWERS, (label, response.status_code, response.text[:200])
        assert response.text != '{"detail":"Not Found"}', (label, "no such route: the refusal proves nothing")
        assert not leaked(world, response.text, sent), (label, leaked(world, response.text, sent)[:3])

    with signed_in_as(B_USER):
        # the JSON API
        refused(
            "tx with A's account",
            "POST",
            "/api/transactions/",
            json={
                "postings": [
                    {"category_id": a["Groceries"], "side": "debit", "amount": "5"},
                    {"account_id": mine, "side": "credit", "amount": "5"},
                ]
            },
        )
        refused("merge into A's account", "POST", f"/api/accounts/{mine}/merge", json={"into": a["Groceries"]})
        refused(
            "a transfer to A's contact",
            "POST",
            f"/api/contacts/{world.contact_ids[0]}/transfers",
            json={"direction": "sent", "purpose": "loan", "amount": "5", "account_id": mine},
        )

        def bill(contact=None, account=None, category=None) -> dict:
            rows = [{"choice": account or mine, "side": "credit", "amount": "10"}]
            if category:
                rows.append({"choice": category, "side": "debit", "amount": "10"})
            contacts = [{"contact_id": contact or world.b_contact["id"]}]
            return {
                "kind": "expense",
                "total": "10",
                "date": "2026-11-01",
                "rows": rows,
                "share": {"kind": "expense", "contacts": contacts},
            }

        for label, body in (
            ("A's contact", bill(contact=world.contact_ids[0])),
            ("A's account", bill(account=a["HDFC"])),
            ("A's category", bill(category=a["Groceries"])),
        ):
            refused(f"a bill shared with {label}", "POST", "/api/entries", json=body)
        # The preview takes neither accounts nor categories: only who shares the bill.
        theirs = bill(contact=world.contact_ids[0])
        refused("a Split with A's contact", "POST", "/api/views/entry-share-preview", json=theirs)
        refused(
            "a settlement from A's account",
            "POST",
            f"/api/contacts/{world.b_contact['id']}/settlements",
            json={"direction": "received", "amount": "5", "account_id": a["HDFC"], "excess_as": "gift"},
        )
        refused(
            "forgiving A's contact",
            "POST",
            f"/api/contacts/{world.contact_ids[0]}/forgive",
            json={"direction": "receivable", "amount": "1", "category_id": bills},
        )
        refused(
            "forgiving under A's category",
            "POST",
            f"/api/contacts/{world.b_contact['id']}/forgive",
            json={"direction": "receivable", "amount": "1", "category_id": a["Groceries"]},
        )
        refused("forgive form of A's contact", "GET", f"/api/views/contacts/{world.contact_ids[0]}/forgive")
        refused(
            "a settlement of A's contact",
            "POST",
            f"/api/contacts/{world.contact_ids[0]}/settlements",
            json={"direction": "received", "amount": "5", "account_id": mine, "excess_as": "gift"},
        )
        refused(
            "a settlement of A's obligation",
            "POST",
            f"/api/contacts/{world.b_contact['id']}/settlements",
            json={
                "direction": "received",
                "amount": "5",
                "account_id": mine,
                "allocation_method": "manual",
                "allocations": [{"obligation_id": world.obligation_ids[0], "amount": "5"}],
            },
        )
        own_entry = next(t["id"] for t in client.get("/api/transactions/").json() if t["payee"] == "Power")

        def loan(paid_from: str, to: str) -> dict:
            lines = [
                {"choice": paid_from, "side": "credit", "amount": "5"},
                {"choice": to, "side": "debit", "amount": "5"},
            ]
            return {"kind": "transfer", "date": "2026-11-01", "rows": lines}

        refused(
            "an entry of B's turned into a loan to A's contact",
            "PUT",
            f"/api/entries/{own_entry}",
            json=loan(mine, world.contact_ids[0]),
        )
        refused(
            "an entry of B's turned into a loan paid from A's account",
            "PUT",
            f"/api/entries/{own_entry}",
            json=loan(a["HDFC"], world.b_contact["id"]),
        )
        refused(
            "a transfer from A's account",
            "POST",
            f"/api/contacts/{world.b_contact['id']}/transfers",
            json={"direction": "sent", "purpose": "loan", "amount": "5", "account_id": a["HDFC"]},
        )
        refused(
            "A's category on B's line",
            "POST",
            "/api/transactions/",
            json={
                "postings": [
                    {
                        "account_id": world.b_roots["Expenses"],
                        "side": "debit",
                        "amount": "5",
                        "category_id": a["Groceries"],
                    },
                    {"account_id": mine, "side": "credit", "amount": "5"},
                ]
            },
        )
        refused(
            "a line that names only A's category",
            "POST",
            "/api/transactions/",
            json={
                "postings": [
                    {"category_id": a["Groceries"], "side": "debit", "amount": "5"},
                    {"account_id": mine, "side": "credit", "amount": "5"},
                ]
            },
        )
        refused("a category merged into A's", "POST", f"/api/categories/{bills}/merge", json={"into": a["Groceries"]})
        refused(
            "batch with A's account",
            "POST",
            "/api/transactions/batch",
            json={
                "transactions": [
                    {
                        "postings": [
                            {"category_id": bills, "side": "debit", "amount": "5"},
                            {"account_id": mine, "side": "credit", "amount": "5"},
                        ]
                    },
                    {
                        "postings": [
                            {"category_id": a["Groceries"], "side": "debit", "amount": "5"},
                            {"account_id": mine, "side": "credit", "amount": "5"},
                        ]
                    },
                ]
            },
        )
        refused(
            "tx both A's",
            "POST",
            "/api/transactions/",
            json={
                "postings": [
                    {"category_id": a["Groceries"], "side": "debit", "amount": "5"},
                    {"account_id": a["HDFC"], "side": "credit", "amount": "5"},
                ]
            },
        )
        refused("account under A's group", "POST", "/api/accounts/", json={"name": "x", "parent_id": a["Banks"]})
        refused(
            "account under A's group (again)", "POST", "/api/accounts/", json={"name": "x", "parent_id": a["Banks"]}
        )
        refused(
            "opening form of A's contact", "GET", "/api/views/opening-form", params={"contact_id": world.contact_ids[0]}
        )
        refused("API reopen A's account", "POST", f"/api/accounts/{a['HDFC']}/reopen")
        refused("API register of A's account", "GET", f"/api/accounts/{a['HDFC']}/register")
        refused("API filter by A's category", "GET", "/api/transactions/", params={"category_id": a["Groceries"]})
        refused(
            "restore into a used ledger",
            "POST",
            "/api/restore",
            files={"file": ("b.json", json.dumps(world.backup), "application/json")},
        )
        refused(
            "entry with A's account",
            "POST",
            "/api/entries",
            json={
                "kind": "expense",
                "rows": [
                    {"choice": a["Groceries"], "side": "debit", "amount": "5"},
                    {"choice": mine, "side": "credit", "amount": "5"},
                ],
            },
        )
        refused("fill A's envelope", "POST", "/api/envelopes/moves", json={"to_envelope_id": treats, "amount": "1"})
        refused(
            "move from A's envelope",
            "POST",
            "/api/envelopes/moves",
            json={"from_envelope_id": treats, "to_envelope_id": b_envelope, "amount": "1", "allow_short": True},
        )
        refused("merge into A's envelope", "POST", f"/api/envelopes/{b_envelope}/merge", json={"into": treats})
        refused("fill A's envelopes", "POST", "/api/envelopes/fill", json={"fills": {treats: "1"}})
        refused(
            "spend from A's envelope",
            "POST",
            "/api/transactions/",
            json={
                "payee": "x",
                "postings": [leg(world.b_bills, "debit", "5"), leg(world.b_mine, "credit", "5")],
                "envelopes": [{"envelope_id": treats, "amount": "5"}],
            },
        )
        # What a phone sends answers 200 and says what became of it.
        epoch = client.get("/api/sync").json()["epoch"]
        gone, no = "gone", "refused"
        everything = 10**9
        row = {"amount": "5"}
        for label, wanted, action in (
            ("delete A's entry", "done", {"do": "delete", "id": world.transaction_ids[0], "based_on": everything}),
            (
                "split A's entry",
                gone,
                {"do": "categories", "id": world.transaction_ids[0], "based_on": everything, "parts": []},
            ),
            (
                "sort A's entry",
                gone,
                {"do": "envelopes", "id": world.transaction_ids[0], "based_on": everything, "parts": []},
            ),
            (
                "record on A's account",
                no,
                {
                    "do": "record",
                    "id": str(uuid4()),
                    "form": {
                        "kind": "transfer",
                        "date": "2026-01-01",
                        "rows": [
                            {"choice": a["HDFC"], "side": "debit", **row},
                            {"choice": mine, "side": "credit", **row},
                        ],
                    },
                },
            ),
            (
                "fill A's envelope from a phone",
                no,
                {"do": "move", "id": str(uuid4()), "move": {"date": "2026-01-01", "to_envelope_id": treats, **row}},
            ),
        ):
            sent = {"epoch": epoch, "key": str(uuid4()), "action": action}
            answer = client.post("/api/sync", json=sent)
            refusals.append(label)
            assert answer.json()["status"] == wanted, (label, answer.text)
            assert not leaked(world, answer.text, json.dumps(sent)), label
    assert len(refusals) >= 18
    assert books_of(client, TEST_USER_ID) == before_a, "A's books were changed"
    assert books_of(client, B_USER) == before_b, "a refused request still changed B's books"


def test_tags_are_per_person(client: TestClient, world: World):
    """B sees none of A's tags, cannot rename or delete them, and may use the same names for their own."""
    mine = sorted(t["tag"] for t in client.get("/api/tags/").json())
    assert "food" in mine and "weekly-shop" in mine
    before = books_of(client, TEST_USER_ID)
    with signed_in_as(B_USER):
        assert client.get("/api/tags/").json() == []
        assert client.patch("/api/tags/food", json={"name": "taken"}).status_code == 404
        assert client.delete("/api/tags/food").status_code == 404
        assert client.get("/api/transactions/", params={"tag": "food"}).json() == []
        made = client.post(
            "/api/transactions/",
            json={"tags": ["food"], "postings": [line(world.b_bills, "debit", "5"), line(world.b_mine, "credit", "5")]},
        )
        assert made.status_code == 201, made.text
        assert [t["tag"] for t in client.get("/api/tags/").json()] == ["food"], "the same name, their own tag"
    assert books_of(client, TEST_USER_ID) == before
    assert sorted(t["tag"] for t in client.get("/api/tags/").json()) == mine, "A's tags are untouched"


def test_a_backup_is_only_ever_the_callers_own(client: TestClient, world: World):
    with signed_in_as(B_USER):
        doc = client.get("/api/backup").json()
    assert {a["name"] for a in doc["accounts"]} == set({a["name"] for a in world.b_backup["accounts"]})
    assert not leaked(world, json.dumps(doc))
    # A's own file restores for a third person without touching A or B.
    before_a, before_b = books_of(client, TEST_USER_ID), books_of(client, B_USER)
    third = UUID("00000000-0000-4000-8000-0000000000c3")
    with signed_in_as(third):
        done = client.post("/api/restore", files={"file": ("b.json", json.dumps(world.backup), "application/json")})
        assert done.status_code == 200, done.text
        theirs = client.get("/api/backup").json()
    assert books_of(client, TEST_USER_ID) == before_a and books_of(client, B_USER) == before_b
    ids_a = {a["id"] for a in world.backup["accounts"]}
    assert not ids_a & {a["id"] for a in theirs["accounts"]}, "restoring makes new rows, never shares A's"


def test_b_erasing_their_own_books_leaves_a_alone(client: TestClient, world: World, monkeypatch):
    from finode.config import settings
    from finode.routers import data as data_router

    before_a = books_of(client, TEST_USER_ID)
    monkeypatch.setattr(settings, "supabase_service_role_key", "sb_secret_x")
    monkeypatch.setattr(settings, "supabase_url", "https://proj.supabase.co")
    deleted = []
    monkeypatch.setattr(data_router, "delete_user", lambda user_id: deleted.append(user_id))
    with signed_in_as(B_USER):
        assert client.post("/api/erase", json={"confirm": "x@example.com"}).status_code == 204
        assert client.post("/api/delete-account", json={"confirm": "x@example.com"}).status_code == 204
    assert deleted == [B_USER], "only B's login"
    assert books_of(client, TEST_USER_ID) == before_a, "A's books are exactly as they were"


# ---- the assistants' door -------------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_b_s_assistant_cannot_reach_a(client: TestClient, session, world: World):
    a = world.accounts
    before_a = books_of(client, TEST_USER_ID)
    secret = make_token(session, B_USER, name="B-Assistant")
    async with running_app(session), mcp_client(secret) as c:

        async def fails(tool: str, **arguments):
            with pytest.raises(ToolFailed):
                payload(await c.call_tool(tool, arguments))

        listed = json.dumps(payload(await c.call_tool("list_accounts", {})))
        assert not leaked(world, listed) and "Mine" in listed
        for tool in ("get_overview", "check_books", "get_envelopes"):
            assert not leaked(world, json.dumps(payload(await c.call_tool(tool, {})))), tool
        assert not leaked(world, json.dumps(payload(await c.call_tool("search_transactions", {}))))
        await fails("get_account", account="HDFC")
        await fails("get_account", account=a["HDFC"])
        await fails("get_transaction", transaction_id=world.transaction_ids[0])
        await fails("update_transaction", transaction_id=world.transaction_ids[0], payee="hacked")
        await fails("delete_transaction", transaction_id=world.transaction_ids[0])
        await fails("record_transaction", amount="1", from_account=a["HDFC"], to_account="Bills")
        await fails("record_transaction", amount="1", from_account="Mine", to_account=a["Groceries"])
        await fails("fill_envelope", envelope=world.envelopes["Treats"], amount="5")
        await fails("update_envelope", envelope=world.envelopes["Treats"], name="hacked")
        await fails("merge_envelopes", envelope="Fun", into=world.envelopes["Treats"])
        await fails("set_envelope_split", transaction_id=world.transaction_ids[0], envelopes=[])
        await fails(
            "record_transaction",
            amount="1",
            from_account="Mine",
            to_account="Bills",
            envelopes=[{"envelope": world.envelopes["Treats"], "amount": "1"}],
        )
        await fails("create_account", name="x", parent=a["Banks"])
    assert books_of(client, TEST_USER_ID) == before_a, "A's books were changed through an assistant"


@pytest.mark.anyio
async def test_a_token_only_ever_acts_as_its_owner(client: TestClient, session, world: World):
    """A's token reads A's books and B's reads B's, whoever is signed in to the app at the time."""
    secret_a = make_token(session, TEST_USER_ID, name="A-Phone")
    secret_b = make_token(session, B_USER, name="B-Phone")
    async with running_app(session):
        async with mcp_client(secret_a) as ca:
            assert "HDFC" in json.dumps(payload(await ca.call_tool("list_accounts", {})))
        async with mcp_client(secret_b) as cb:
            assert "HDFC" not in json.dumps(payload(await cb.call_tool("list_accounts", {})))


# ---- doors without a sign-in ----------------------------------------------------------------------------------


def test_nothing_answers_without_a_sign_in(session, world: World):
    app.dependency_overrides.pop(require_authenticated_user, None)
    app.dependency_overrides[get_db_session] = lambda: session
    try:
        with TestClient(app, follow_redirects=False) as anonymous:
            problems = []
            checked = 0
            for method, template in sorted(every_route()):
                if (method, template) in PUBLIC or method == "HEAD":
                    continue
                url = template
                for name in (
                    "account_id",
                    "transaction_id",
                    "token_id",
                    "grant_id",
                    "category_id",
                    "name",
                ):
                    url = url.replace("{" + name + "}", str(world.transaction_ids[0]))
                response = anonymous.request(method, url, json={})
                checked += 1
                ok = response.status_code in (401, 403)
                if not ok or leaked(world, response.text):
                    problems.append((method, url, response.status_code))
            assert checked > 100 and not problems, problems[:10]
            # the assistants' door wants a token
            assert anonymous.post("/mcp", json={}).status_code == 401
            assert (
                anonymous.post("/mcp", json={}, headers={"Authorization": "Bearer fin_notarealtoken"}).status_code
                == 401
            )
    finally:
        app.dependency_overrides.clear()
