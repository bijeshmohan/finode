"""The change feed (/api/sync): a phone that follows it has the same books as the server, whatever happened since."""

import random
import re
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from finode.auth.identity import CurrentUser, require_authenticated_user
from finode.main import app
from finode.models import SYNCED
from finode.repositories.sync import SyncRepository
from tests.books import category, fill, new_envelope, post_account, split
from tests.conftest import TEST_USER_ID
from tests.data.test_backup import rich  # noqa: F401  (a ledger that uses every feature)


class Phone:
    """A phone's copy of the books, kept by the rules of docs/developer/reference/sync.md and nothing else."""

    def __init__(self, client, page: int = 2000):
        self.client, self.page = client, page
        self.epoch, self.revision = None, 0
        self.tables: dict[str, dict[str, dict]] = {name: {} for name in SYNCED}
        self.downloads = 0

    def pull(self) -> list[dict]:
        pages, epoch, after = [], self.epoch, self.revision
        while not pages or pages[-1]["more"]:
            params = {"after": after, "limit": self.page} | ({"epoch": epoch} if epoch else {})
            response = self.client.get("/api/sync", params=params)
            assert response.status_code == 200, response.text
            pages.append(response.json())
            epoch, after = pages[-1]["epoch"], pages[-1]["revision"]
        for page in pages:
            self.apply(page)
        self.epoch, self.revision = epoch, after
        self.check(pages[-1]["totals"])
        return pages

    def apply(self, page: dict) -> None:
        if page["reset"]:
            self.downloads += 1
            self.tables = {name: {} for name in SYNCED}
        for table, rows in page["rows"].items():
            for row in rows:
                self.tables[table][self.key(table, row)] = row
        for table, keys in page["deleted"].items():
            for key in keys:
                self.tables[table].pop(key, None)

    @staticmethod
    def key(table: str, row: dict) -> str:
        """As both apps name a row they keep (`StoredRow.init` in Copy.swift, `keyOf` in Copy.kt): ids without hyphens."""
        return "profile" if table == "profiles" else ":".join(row[part].replace("-", "") for part in SYNCED[table])

    def check(self, totals: dict) -> None:
        accounts: dict[str, Decimal] = {}
        for line in self.tables["postings"].values():
            assert UUID(line["transaction_id"]).hex in self.tables["transactions"], "a line without its entry"
            assert UUID(line["account_id"]).hex in self.tables["accounts"], "a line without its account"
            signed = Decimal(line["amount"]) * (1 if line["side"] == "debit" else -1)
            accounts[line["account_id"]] = accounts.get(line["account_id"], Decimal(0)) + signed
        assert accounts == {k: Decimal(v) for k, v in totals["accounts"].items()}
        assert sum(accounts.values()) == 0
        envelopes: dict[str, Decimal] = {}
        for leg in self.tables["legs"].values():
            assert UUID(leg["move_id"]).hex in self.tables["moves"], "a leg without its move"
            envelopes[leg["envelope_id"]] = envelopes.get(leg["envelope_id"], Decimal(0)) + Decimal(leg["amount"])
        assert envelopes == {k: Decimal(v) for k, v in totals["envelopes"].items()}


def assert_same(phone: Phone, fresh: Phone) -> None:
    """What the phone followed step by step is what a new phone downloads."""
    fresh.pull()
    assert phone.tables == fresh.tables


def test_a_first_download_has_everything_and_the_next_one_nothing(client, rich):
    phone = Phone(client)
    pages = phone.pull()
    assert len(pages) == 1 and pages[0]["reset"] and not pages[0]["deleted"].get("accounts")
    assert all(phone.tables[name] for name in SYNCED), "the fixture uses every table"
    again = phone.pull()
    assert again[0]["rows"] == {} and again[0]["deleted"] == {} and not again[0]["reset"]


def test_small_pages_come_to_the_same_books(client, rich):
    phone = Phone(client, page=7)
    pages = phone.pull()
    assert len(pages) > 5
    assert [p["reset"] for p in pages] == [True] + [False] * (len(pages) - 1)
    assert all(p["totals"] is None for p in pages[:-1])
    assert_same(phone, Phone(client))


def test_a_new_contact_starts_with_their_roots_and_settings(client):
    phone = Phone(client)
    phone.pull()
    assert {"Assets", "Liabilities", "Equity", "Income", "Expenses"} <= {
        a["name"] for a in phone.tables["accounts"].values()
    }
    assert [p["currency"] for p in phone.tables["profiles"].values()] == ["INR"]


def test_the_rows_leave_out_whose_they_are(client, rich):
    text = client.get("/api/sync").text
    assert "user_id" not in text and "book_id" not in text and str(TEST_USER_ID) not in text


def test_an_account_still_says_it_is_not_pinned_for_the_iphone_app_from_before(client, rich):
    """The column is gone, but an app installed before 2026-12-27 cannot read an account without it."""
    accounts = client.get("/api/sync").json()["rows"]["accounts"]
    assert accounts and all(a["pinned"] is False for a in accounts)


def test_moments_read_the_same_whatever_the_database_and_sort_as_text(client, rich):
    phone = Phone(client)
    phone.pull()
    made = [entry["created"] for entry in phone.tables["transactions"].values()]
    assert all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z", moment) for moment in made)


@pytest.mark.parametrize("seed", range(6))
def test_two_phones_follow_a_random_history(client, root_accounts, seed):
    rng = random.Random(seed)
    accounts = [post_account(client, {"name": f"A{i}", "type": "assets.cash"}).json()["id"] for i in range(3)]
    accounts.append(post_account(client, {"name": "Card", "type": "liabilities.cards"}).json()["id"])
    categories = [category(client, f"C{i}")["id"] for i in range(3)]
    envelopes = [new_envelope(client, f"E{i}") for i in range(3)]
    often, seldom = Phone(client, page=rng.choice([1, 5, 2000])), Phone(client, page=rng.choice([3, 2000]))
    entries: list[str] = []

    def spend(body: dict) -> dict:
        amount = str(rng.randint(1, 500))
        return body | {
            "date": f"2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
            "tags": rng.sample(["trip", "work", "home"], rng.randint(0, 2)),
            "envelopes": split((rng.choice(envelopes), amount)),
            "postings": [
                {"category_id": rng.choice(categories), "side": "debit", "amount": amount},
                {"account_id": rng.choice(accounts), "side": "credit", "amount": amount},
            ],
        }

    for step in range(60):
        what = rng.random()
        if what < 0.5 or not entries:
            made = client.post("/api/transactions/", json=spend({"payee": f"P{step}"}))
            assert made.status_code == 201, made.text
            entries.append(made.json()["id"])
        elif what < 0.7:
            changed = client.patch(f"/api/transactions/{rng.choice(entries)}", json=spend({"payee": f"Q{step}"}))
            assert changed.status_code == 200, changed.text
        elif what < 0.85:
            gone = entries.pop(rng.randrange(len(entries)))
            assert client.delete(f"/api/transactions/{gone}").status_code == 204
        elif what < 0.95:
            assert fill(client, rng.choice(envelopes)["id"], rng.randint(1, 50)).status_code == 201
        else:
            renamed = client.patch(f"/api/accounts/{rng.choice(accounts)}", json={"details": f"D{step}"})
            assert renamed.status_code == 200, renamed.text
        if rng.random() < 0.5:
            often.pull()
        if rng.random() < 0.1:
            seldom.pull()
    often.pull()
    seldom.pull()
    assert often.tables == seldom.tables
    assert_same(often, Phone(client))
    assert often.downloads == seldom.downloads == 1


def test_an_unused_envelope_and_a_tag_that_go_leave_the_phone(client, root_accounts):
    """Nothing in the totals tells of these, so only the deleted key can (2026-12-24: a deleted envelope stayed)."""
    phone = Phone(client)
    envelope = new_envelope(client, "Vacation")["id"]
    lines = [{"category_id": category(client, "Food")["id"], "side": "debit", "amount": "5"}]
    lines.append({"account_id": post_account(client, {"name": "Bank", "type": "assets.cash"}).json()["id"]})
    lines[1] |= {"side": "credit", "amount": "5"}
    made = client.post("/api/transactions/", json={"postings": lines, "tags": ["trip"]})
    assert made.status_code == 201, made.text
    phone.pull()
    assert "Vacation" in {e["name"] for e in phone.tables["envelopes"].values()} and phone.tables["transaction_tags"]
    assert client.delete(f"/api/envelopes/{envelope}").json()["outcome"] == "deleted"
    assert client.patch(f"/api/transactions/{made.json()['id']}", json={"tags": []}).status_code == 200
    phone.pull()
    assert "Vacation" not in {e["name"] for e in phone.tables["envelopes"].values()}
    assert not phone.tables["transaction_tags"]
    assert phone.downloads == 1


def test_a_merge_reaches_the_phone(client, root_accounts):
    keep, gone = (post_account(client, {"name": n, "type": "assets.cash"}).json()["id"] for n in ("Keep", "Gone"))
    food = category(client, "Food")["id"]
    for account in (keep, gone):
        lines = [{"category_id": food, "side": "debit", "amount": "5"}]
        lines.append({"account_id": account, "side": "credit", "amount": "5"})
        assert client.post("/api/transactions/", json={"postings": lines}).status_code == 201
    phone = Phone(client)
    phone.pull()
    merged = client.post(f"/api/accounts/{gone}/merge", json={"into": keep})
    assert merged.status_code == 200, merged.text
    phone.pull()
    assert {UUID(gone).hex, UUID(keep).hex} & set(phone.tables["accounts"]) == {UUID(keep).hex}
    assert {p["account_id"] for p in phone.tables["postings"].values()} == {keep, food}


def test_erasing_the_books_makes_the_phone_start_again_and_keeps_the_settings(client, rich):
    phone = Phone(client)
    phone.pull()
    before = phone.epoch
    assert client.post("/api/erase", json={"confirm": "test@example.com"}).status_code == 204
    phone.pull()
    assert phone.epoch != before and phone.downloads == 2
    assert not phone.tables["transactions"] and not phone.tables["contacts"]
    assert len(phone.tables["profiles"]) == 1


def test_an_unknown_epoch_or_a_revision_ahead_starts_again(client, rich):
    phone = Phone(client)
    phone.pull()
    head = phone.revision
    assert client.get("/api/sync", params={"epoch": "0" * 32, "after": head}).json()["reset"]
    assert client.get("/api/sync", params={"epoch": phone.epoch, "after": head + 1}).json()["reset"]
    assert client.get("/api/sync", params={"after": head}).json()["reset"], "no epoch: nothing to continue"
    assert client.get("/api/sync", params={"epoch": phone.epoch, "after": -1}).status_code == 422


def test_nothing_of_another_contacts_is_in_the_feed(client, session, rich):
    mine = Phone(client)
    mine.pull()
    other = CurrentUser(id=uuid4(), email=None)
    app.dependency_overrides[require_authenticated_user] = lambda: other
    theirs = Phone(client)
    # Even asking to continue from my place gives them only their own.
    theirs.epoch, theirs.revision = mine.epoch, 1
    theirs.pull()
    assert theirs.epoch != mine.epoch
    for table in SYNCED:
        if table != "profiles":
            assert not set(theirs.tables[table]) & set(mine.tables[table])
    key = next(iter(mine.tables["transactions"]))
    assert SyncRepository(session, other.id).rows("transactions", [UUID(key).hex]) == {}


def test_books_without_a_revision_are_not_handed_out(client, monkeypatch):
    monkeypatch.setattr(SyncRepository, "state", lambda self: None)
    with pytest.raises(RuntimeError, match="are the sync triggers installed"):
        client.get("/api/sync")
