"""What each route answers when it cannot do what was asked: the status and the reason, for things that are not there,
that finode keeps to itself, and that are not a request it can read."""

import pytest

from finode.config import settings
from finode.services.contacts.contact_summary import ContactSummaryService
from tests.books import category, post_account

GONE = "00000000-0000-4000-8000-0000000000aa"
DAY = "2026-10-01"
LONG_AGO = "1999-01-01"


@pytest.fixture
def books(client, root_accounts) -> dict[str, str]:
    bank = post_account(client, {"name": "HDFC", "parent_id": root_accounts["Assets"], "balance": "5000"}).json()
    food, salary = category(client, "Food"), category(client, "Salary", "income")
    asha = client.post("/api/contacts/", json={"name": "Asha"}).json()
    entry = client.post(
        "/api/transactions/",
        json={
            "date": DAY,
            "tags": ["trip"],
            "postings": [
                {"category_id": food["id"], "side": "debit", "amount": "10"},
                {"account_id": bank["id"], "side": "credit", "amount": "10"},
            ],
        },
    )
    assert entry.status_code == 201, entry.text
    accounts = client.get("/api/accounts/").json()
    waiting = next(
        c for c in client.get("/api/categories/", params={"kind": "expense"}).json() if c["name"] == "Uncategorised"
    )
    return {
        "bank": bank["id"],
        "cash": next(a["id"] for a in accounts if a["name"] == "Cash"),
        "assets": root_accounts["Assets"],
        "food": food["id"],
        "salary": salary["id"],
        "asha": asha["id"],
        "entry": entry.json()["id"],
        "waiting": waiting["id"],
        "gone": GONE,
    }


def lines(bank: str, food: str, amount: str = "5") -> list[dict]:
    return [
        {"category_id": food, "side": "debit", "amount": amount},
        {"account_id": bank, "side": "credit", "amount": amount},
    ]


NO_BODY = None
ROWS = [
    {"choice": "{food}", "side": "debit", "amount": "5"},
    {"choice": "{bank}", "side": "credit", "amount": "5"},
]
CASES = [
    ("patch", "/api/accounts/{gone}", {"name": "New"}, 404, "account not found"),
    ("patch", "/api/accounts/{assets}", {"name": "New"}, 400, "cannot change name"),
    ("delete", "/api/accounts/{gone}", NO_BODY, 404, "account not found"),
    ("delete", "/api/accounts/{cash}", NO_BODY, 400, "cannot delete system account 'Cash'"),
    ("delete", "/api/accounts/{bank}", NO_BODY, 409, "'HDFC' has entries, so it can't be deleted: close it instead!"),
    ("post", "/api/accounts/{gone}/close", NO_BODY, 404, "account not found"),
    ("post", "/api/accounts/{gone}/reopen", NO_BODY, 404, "account not found"),
    ("patch", "/api/categories/{gone}", {"name": "New"}, 404, "not found"),
    ("patch", "/api/categories/{waiting}", {"name": "New"}, 400, "cannot be renamed"),
    ("post", "/api/categories/{gone}/delete", NO_BODY, 404, "not found"),
    ("post", "/api/categories/{waiting}/delete", NO_BODY, 400, "built-in"),
    ("post", "/api/contacts/", {"name": "Asha"}, 400, "already"),
    ("post", "/api/contacts/", {"name": "Ravi", "opening": {"direction": "receivable", "amount": "0"}}, 422, "amount"),
    ("patch", "/api/contacts/{gone}", {"name": "New"}, 404, "contact not found"),
    (
        "post",
        "/api/contacts/{gone}/settlements/preview",
        {"direction": "received", "amount": "5", "account_id": "{bank}"},
        404,
        "contact not found",
    ),
    ("post", "/api/contacts/{gone}/forgive", {"direction": "receivable", "amount": "5"}, 404, "contact not found"),
    ("put", "/api/entries/{gone}", {"kind": "expense", "rows": ROWS}, 404, "transaction not found"),
    ("patch", "/api/tags/-bad-", {"name": "holiday"}, 404, "tag not found"),
    ("patch", "/api/tags/trip", {"name": "1st"}, 400, "tag"),
    ("patch", "/api/transactions/{gone}", {"payee": "x"}, 404, "not found"),
    ("delete", "/api/transactions/{gone}", NO_BODY, 404, "transaction not found"),
    ("delete", "/api/transactions/{gone}?dry_run=true", NO_BODY, 404, "transaction not found"),
    ("get", "/api/views/opening-form?contact_id={asha}&transaction_id={gone}", NO_BODY, 404, "entry not found"),
    ("get", "/api/views/opening-form?contact_id={gone}", NO_BODY, 404, "contact not found"),
    ("get", "/api/views/entry-form?repeat={gone}", NO_BODY, 404, "not found"),
    ("get", "/api/views/entry-form?related={gone}", NO_BODY, 404, "not found"),
    ("get", "/api/views/entry-form?transaction_id={gone}", NO_BODY, 404, "not found"),
]


def filled(value, books: dict[str, str]):
    if isinstance(value, str):
        return value.format(**books)
    if isinstance(value, list):
        return [filled(v, books) for v in value]
    return {k: filled(v, books) for k, v in value.items()} if isinstance(value, dict) else value


@pytest.mark.parametrize(
    ("method", "url", "body", "status", "why"), CASES, ids=[f"{c[0]} {c[1]} {c[3]}" for c in CASES]
)
def test_a_request_that_cannot_be_done_says_why(client, books, method, url, body, status, why):
    answer = client.request(method, filled(url, books), json=filled(body, books))
    assert answer.status_code == status, answer.text
    assert why in answer.text


def test_a_batch_names_what_is_wrong_and_nothing_is_saved(client, books, monkeypatch):
    good = {"date": DAY, "postings": lines(books["bank"], books["food"])}
    before = len(client.get("/api/transactions/").json())
    for batch, why in (
        ([good] * 51, "at most 50"),
        ([good, {"date": DAY, "postings": lines(GONE, books["food"])}], "entry 2"),
        ([{**good, "envelopes": [{"envelope_id": GONE, "amount": "5"}]}], "entry 1: envelope not found"),
    ):
        answer = client.post("/api/transactions/batch", json={"transactions": batch})
        assert answer.status_code in (400, 422) and why in answer.text, answer.text
    monkeypatch.setattr(settings, "max_transactions_per_day", 1)
    full = client.post("/api/transactions/batch", json={"transactions": [good, good]})
    assert full.status_code == 400 and "new transactions a day" in full.text
    assert len(client.get("/api/transactions/").json()) == before


def test_an_entry_beyond_the_days_room_is_refused(client, books, monkeypatch):
    monkeypatch.setattr(settings, "max_transactions_per_day", 1)
    form = {
        "kind": "expense",
        "rows": [
            {"choice": books["food"], "side": "debit", "amount": "5"},
            {"choice": books["bank"], "side": "credit", "amount": "5"},
        ],
    }
    new = client.post("/api/entries", json=form)
    assert new.status_code == 400 and "new transactions a day" in new.text


SPLIT = "/api/views/entry-share-preview"


@pytest.mark.parametrize(
    ("share", "total", "why"),
    [
        ({"kind": "expense", "contacts": [{"contact_id": GONE}]}, "10", "contact not found"),
        ({"kind": "expense", "contacts": [{"contact_id": "{asha}"}]}, "-10", ""),
        ({"kind": "income", "account_id": "{bank}", "contacts": [{"contact_id": GONE, "theirs": "1"}]}, "10", "found"),
    ],
)
def test_a_split_that_cannot_be_saved_yet_says_why(client, books, share, total, why):
    share = {**filled(share, books), "contacts": [filled(c, books) for c in share["contacts"]]}
    answer = client.post(SPLIT, json={"total": total, "share": share})
    assert answer.status_code in (400, 404) and why in answer.text, answer.text


def test_an_income_split_is_shown_before_it_is_saved(client, books):
    share = {
        "kind": "income",
        "account_id": books["bank"],
        "category_id": books["salary"],
        "contacts": [{"contact_id": books["asha"], "theirs": "40"}],
    }
    answer = client.post(SPLIT, json={"total": "100", "payee": "Rent", "share": share})
    assert answer.status_code == 200, answer.text
    assert answer.json()["kind"] == "income"


def test_a_debt_let_go_that_cannot_be_read_back_is_not_called_done(client, books, monkeypatch):
    lent = {"direction": "sent", "purpose": "loan", "amount": "5", "account_id": books["bank"]}
    assert client.post(f"/api/contacts/{books['asha']}/transfers", json=lent).status_code == 201
    monkeypatch.setattr(ContactSummaryService, "entry", lambda *_: None)
    what = {"direction": "receivable", "amount": "5"}
    assert client.post(f"/api/contacts/{books['asha']}/forgive", json=what).status_code == 404
