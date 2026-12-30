"""A backup that is not sound is refused with what is wrong with it, and nothing of it is saved. Each case spoils one
thing in a good file."""

import json
from collections.abc import Callable
from copy import deepcopy
from uuid import uuid4

import pytest

from finode.config import settings
from finode.repositories import TransactionRepository
from finode.services.data.backup import BackupService
from finode.services.data.erase import EraseService
from tests.conftest import TEST_USER_ID
from tests.data.test_backup import OTHER, as_user, rich  # noqa: F401 - a fixture

GONE = "00000000-0000-4000-8000-0000000000ff"
Spoil = Callable[[dict], object]


def named(rows: list[dict], name: str) -> dict:
    return next(r for r in rows if r["name"] == name)


def entry(doc: dict, payee: str) -> dict:
    return next(t for t in doc["transactions"] if t["payee"] == payee)


def account_under(doc: dict, parent: str, **changed: object) -> None:
    root = named(doc["accounts"], parent)
    doc["accounts"].append({"id": str(uuid4()), "parent_id": root["id"], "name": "Extra", **changed})


def deep(doc: dict) -> None:
    """A chain of accounts deeper than any version of finode made."""
    parent = named(doc["accounts"], "HDFC")
    for n in range(8):
        child = {"id": str(uuid4()), "parent_id": parent["id"], "name": f"Level {n}"}
        doc["accounts"].append(child)
        parent = child


def line_with_category(doc: dict, account: dict, category: dict) -> None:
    entry(doc, "Employer")["postings"][0] |= {"account": account["id"], "category": category["id"]}


ACCOUNTS: dict[str, Spoil] = {
    "is not one finode knows": lambda d: d["profile"].update(default_currency="XXQ"),
    "an account id appears twice": lambda d: d["accounts"].append(dict(named(d["accounts"], "HDFC"))),
    "top-level account 'Extra' is not one of": lambda d: d["accounts"].append({"id": str(uuid4()), "name": "Extra"}),
    "has a parent that is not in the file": lambda d: named(d["accounts"], "HDFC").update(parent_id=GONE),
    "account 'HDFC' holds USD": lambda d: named(d["accounts"], "HDFC").update(commodity="USD"),
    "contains ':'": lambda d: named(d["accounts"], "HDFC").update(name="HD:FC"),
    "levels deep": deep,
    "those hold categories": lambda d: account_under(d, "Expenses"),
}

ENTRIES: dict[str, Spoil] = {
    "has a reference but no source": lambda d: entry(d, "Employer").update(external_id="1", source=None),
    "that another entry has": lambda d: entry(d, "Employer").update(external_id="msg-9", source="Gmail"),
    "has fewer than two postings": lambda d: entry(d, "Employer").update(postings=entry(d, "Employer")["postings"][:1]),
    "has a posting that is not positive": lambda d: entry(d, "Employer")["postings"][0].update(amount="-1"),
}

ENVELOPES: dict[str, Spoil] = {
    "two envelopes in the file have the same id": lambda d: d["envelopes"].append(dict(d["envelopes"][0])),
    "Credit Dues has the id of one": lambda d: d.update(credit_envelope_id=d["envelopes"][0]["id"]),
    "the same one on both sides or no amount": lambda d: d["envelope_moves"][0].update(amount="0"),
    "a move refers to an envelope": lambda d: d["envelope_moves"][0].update(to_envelope_id=GONE),
    "is split into an envelope that is not": lambda d: entry(d, "EMI")["envelopes"][0].update(envelope=GONE),
    "a budget entry refers to a category": lambda d: d.update(
        allocations=[{"month": "2026-09-01", "category_id": GONE, "amount": "1"}]
    ),
}

CATEGORIES: dict[str, Spoil] = {
    "a category id appears twice": lambda d: d["categories"].append(dict(d["categories"][0])),
    "is neither spending nor earning": lambda d: named(d["categories"], "Rent").update(kind="saving"),
    "is inside a category that is missing": lambda d: named(d["categories"], "Rent").update(parent_id=GONE),
    "has no name, or a name that is too long": lambda d: named(d["categories"], "Rent").update(name=" "),
    "appears twice in the same place": lambda d: named(d["categories"], "Rent").update(name="salary"),
    "uses a category that is not in the file": lambda d: line_with_category(
        d, named(d["accounts"], "Income"), {"id": GONE}
    ),
    "puts an expense category on a line to Income": lambda d: line_with_category(
        d, named(d["accounts"], "Income"), named(d["categories"], "EMI")
    ),
    "on a line to an equity account": lambda d: line_with_category(
        d, named(d["accounts"], "Opening Balances"), named(d["categories"], "EMI")
    ),
    "on a line to a balance-sheet account": lambda d: line_with_category(
        d, named(d["accounts"], "HDFC"), named(d["categories"], "Salary")
    ),
}

CONTACTS: dict[str, Spoil] = {
    "a settlement refers to an obligation or an entry": lambda d: d["settlements"][0].update(obligation=GONE),
}


@pytest.fixture
def refused(client, rich):
    """Why a restore for somebody else refuses the file once it is spoiled."""
    good = client.get("/api/backup").json()

    def why(spoil: Spoil) -> str:
        doc = deepcopy(good)
        spoil(doc)
        as_user(OTHER)
        try:
            answer = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
            assert client.get("/api/transactions/").json() == [], "nothing of a refused file is saved"
        finally:
            as_user(TEST_USER_ID)
        assert answer.status_code == 400, answer.text
        return answer.text

    return why


@pytest.mark.parametrize("cases", [ACCOUNTS, ENTRIES, ENVELOPES, CATEGORIES, CONTACTS])
def test_each_thing_that_is_wrong_is_named(refused, cases):
    for said, spoil in cases.items():
        assert said.removeprefix("a move ") in refused(spoil), said


def many(rows: list[dict], n: int = 30, **changed: object) -> list[dict]:
    return [{**rows[0], "id": str(uuid4()), **changed} for _ in range(n)]


def test_a_file_full_of_mistakes_stops_at_some_point(refused):
    """Twenty reasons are plenty: the rest of the file is not read for more."""

    def entries(d: dict) -> None:
        d["transactions"] = many([entry(d, "Employer")], postings=[])

    def contacts(d: dict) -> None:
        d["contacts"] = many(d["contacts"], name="")

    def lines(d: dict) -> None:
        bad = {**entry(d, "Employer")["postings"][0], "category": GONE}
        good = entry(d, "Employer")["postings"]
        entry(d, "Employer")["postings"] = [bad] * 30 + [{**good[1], "amount": str(30 * float(good[1]["amount"]))}]

    for spoil in (entries, contacts, lines):
        assert "in the file" in (why := refused(spoil)) or "fewer than two" in why or "no usable name" in why


def test_a_file_of_another_shape_is_refused(client, root_accounts):
    def said(body: object) -> str:
        answer = client.post("/api/restore", files={"file": ("b.json", json.dumps(body), "application/json")})
        assert answer.status_code == 400
        return answer.text

    assert "not a finode backup" in said([1, 2])
    assert "accounts" in said({"format": "finode-backup", "version": 1, "accounts": "none"})


def test_the_builtin_uncategorised_of_an_older_file_stays_on_the_root(client, rich):
    """Before version 10 a file wrote Uncategorised as a category of its own."""
    doc = client.get("/api/backup").json()
    old = {"id": str(uuid4()), "name": "Uncategorised", "kind": "spending", "system_key": "uncategorised.spending"}
    doc["categories"].append(old)
    root = named(doc["accounts"], "Expenses")["id"]
    entry(doc, "Milk")["postings"][0] |= {"account": root, "category": old["id"]}
    doc["version"] = 9
    as_user(OTHER)
    try:
        answer = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert answer.status_code == 200, answer.text
        milk = next(t for t in client.get("/api/transactions/").json() if t["payee"] == "Milk")
        uncategorised = {
            c["id"] for c in client.get("/api/categories/").json() if c["system_key"] == "uncategorised.expense"
        }
        spent = next(p for p in milk["postings"] if p["side"] == "debit")
        assert spent["category_id"] in {None, *uncategorised}
        assert len([c for c in client.get("/api/categories/").json() if c["name"] == "Uncategorised"]) <= 2
    finally:
        as_user(TEST_USER_ID)


def test_a_file_without_credit_dues_restores(client, rich):
    doc = client.get("/api/backup").json()
    dues = doc.pop("credit_envelope_id")
    doc["envelope_moves"] = [
        m for m in doc["envelope_moves"] if dues not in (m["from_envelope_id"], m["to_envelope_id"])
    ]
    as_user(OTHER)
    try:
        answer = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert answer.status_code == 200, answer.text
    finally:
        as_user(TEST_USER_ID)


def test_a_restore_or_an_erase_that_breaks_half_way_leaves_the_books_as_they_were(client, session, rich, monkeypatch):
    before = client.get("/api/transactions/").json()

    def broken(*_: object, **__: object) -> None:
        raise RuntimeError("the database went away")

    monkeypatch.setattr(EraseService, "_delete", broken)
    with pytest.raises(RuntimeError):
        EraseService(session, TEST_USER_ID).erase_books()
    monkeypatch.undo()
    assert client.get("/api/transactions/").json() == before
    monkeypatch.setattr(settings, "supabase_url", None)
    doc = client.get("/api/backup").json()
    monkeypatch.setattr(TransactionRepository, "create_many", broken)
    monkeypatch.setattr(BackupService, "_apply_party", broken)
    as_user(OTHER)
    try:
        with pytest.raises(RuntimeError):
            client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        monkeypatch.undo()
        assert client.get("/api/transactions/").json() == []
    finally:
        as_user(TEST_USER_ID)


def test_contacts_from_before_they_had_accounts_outside_the_budget(client, rich):
    """A file from before 2026-12-08 names two accounts for each; one that names only three is not sound."""
    doc = client.get("/api/backup").json()
    three = deepcopy(doc)
    three["contacts"][0]["payable_outside_account"] = None
    outside = {c[f"{role}_outside_account"] for c in doc["contacts"] for role in ("receivable", "payable")}
    for c in doc["contacts"]:
        c["receivable_outside_account"] = c["payable_outside_account"] = None
    doc["accounts"] = [a for a in doc["accounts"] if a["id"] not in outside]
    as_user(OTHER)
    try:
        answer = client.post("/api/restore", files={"file": ("b.json", json.dumps(three), "application/json")})
        assert "needs its own account under Liabilities" in answer.text
        answer = client.post("/api/restore", files={"file": ("b.json", json.dumps(doc), "application/json")})
        assert answer.status_code == 200 and answer.json()["contacts"] == 2, answer.text
    finally:
        as_user(TEST_USER_ID)
