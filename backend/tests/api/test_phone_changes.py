"""What a phone sends (`POST /api/sync`): made once, through the ordinary rules, and never over someone else's change."""

import random
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlmodel import Session

from finode.clock import local_today
from tests.api.test_sync import Phone
from tests.books import category, new_envelope, post_account


@pytest.fixture
def books(client):
    accounts = client.get("/api/accounts/").json()
    assets = next(a["id"] for a in accounts if a["name"] == "Assets")
    return {
        "hdfc": post_account(client, {"name": "HDFC", "parent_id": assets, "balance": "5000"}).json()["id"],
        "cash": post_account(client, {"name": "Wallet", "parent_id": assets}).json()["id"],
        "food": category(client, "Food")["id"],
        "treats": new_envelope(client, "Treats")["id"],
        "rent": new_envelope(client, "Rent")["id"],
    }


def spend(books, amount="100", payee="Shop", **extra) -> dict:
    return {
        "kind": "expense",
        "date": str(local_today()),
        "payee": payee,
        "rows": [
            {"choice": books["food"], "side": "debit", "amount": amount},
            {"choice": books["hdfc"], "side": "credit", "amount": amount},
        ],
        **extra,
    }


def send(client, phone: Phone, action: dict, key: str | None = None) -> dict:
    body = {"epoch": phone.epoch, "key": key or str(uuid4()), "action": action}
    response = client.post("/api/sync", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def pulled(client) -> Phone:
    phone = Phone(client)
    phone.pull()
    return phone


def record(client, phone, books, **extra) -> tuple[str, int]:
    entry = str(uuid4())
    sent = send(client, phone, {"do": "record", "id": entry, "form": spend(books, **extra)})
    assert sent["status"] == "done", sent
    return entry, sent["revision"]


def test_a_phone_names_its_entry_and_may_go_on_changing_it(client, books):
    phone = pulled(client)
    entry, revision = record(client, phone, books)
    steps = [
        {"do": "change", "form": spend(books, "250", "Market", tags=["trip"])},
        {"do": "envelopes", "parts": [{"envelope_id": books["treats"], "amount": "50"}]},
        {"do": "categories", "parts": []},
        {"do": "change", "form": spend(books, "250", "Market")},
    ]
    for step in steps:  # each based on the answer to the one before: nothing was downloaded in between
        sent = send(client, phone, {**step, "id": entry, "based_on": revision})
        assert sent["status"] == "done", (step, sent)
        assert sent["revision"] >= revision
        revision = sent["revision"]
    phone.pull()
    assert revision == phone.revision
    assert phone.tables["transactions"][entry]["payee"] == "Market"
    assert send(client, phone, {"do": "delete", "id": entry, "based_on": revision})["status"] == "done"
    phone.pull()
    assert entry not in phone.tables["transactions"]


@pytest.mark.parametrize("deleted", [False, True])
def test_a_change_sent_twice_is_made_once(client, books, deleted):
    phone = pulled(client)
    action = {"do": "record", "id": str(uuid4()), "form": spend(books)}
    first = send(client, phone, action, "the-same-key")
    if deleted:  # even when the entry is gone since: it is not recorded again
        client.delete(f"/api/transactions/{action['id']}")
    assert send(client, phone, action, "the-same-key") == first
    phone.pull()
    assert (action["id"] in phone.tables["transactions"]) != deleted
    move = {"do": "move", "id": str(uuid4()), "move": {"date": str(local_today()), "to_envelope_id": books["rent"]}}
    move["move"]["amount"] = "40"
    assert send(client, phone, move, "a-move-key") == send(client, phone, move, "a-move-key")
    phone.pull()
    assert (
        sum(Decimal(leg["amount"]) for leg in phone.tables["legs"].values() if leg["envelope_id"] == books["rent"])
        == 40
    )


ELSEWHERE = {
    "its amount": lambda c, b, e: c.put(f"/api/entries/{e}", json=spend(b, "7", tags=["trip"])),
    "its payee": lambda c, b, e: c.patch(f"/api/transactions/{e}", json={"payee": "Other"}),
    "a tag taken off": lambda c, b, e: c.patch(f"/api/transactions/{e}", json={"tags": []}),
    "its envelopes": lambda c, b, e: c.put(
        f"/api/envelopes/entries/{e}", json={"parts": [{"envelope_id": b["rent"], "amount": "5"}]}
    ),
    "its categories": lambda c, b, e: c.put(f"/api/transactions/{e}/categories", json={"parts": []}),
}


@pytest.mark.parametrize("what", ELSEWHERE)
def test_a_change_made_elsewhere_is_never_overwritten(client, books, what):
    phone = pulled(client)
    entry, revision = record(client, phone, books, tags=["trip"])
    other, _ = record(client, phone, books, payee="Another")
    assert ELSEWHERE[what](client, books, entry).status_code == 200
    phone.pull()
    before = phone.tables
    for action in (
        {"do": "change", "form": spend(books, "999")},
        {"do": "delete"},
        {"do": "envelopes", "parts": []},
        {"do": "categories", "parts": []},
    ):
        sent = send(client, phone, {**action, "id": entry, "based_on": revision})
        assert sent["status"] == "clash", (action, sent)
    phone.pull()
    assert phone.tables == before, "a clash changed something"
    # Having seen it, the person may still have their way; and the other entry was never in question.
    assert send(client, phone, {"do": "delete", "id": entry, "based_on": phone.revision})["status"] == "done"
    assert send(client, phone, {"do": "delete", "id": other, "based_on": phone.revision})["status"] == "done"


def test_an_entry_deleted_elsewhere(client, books):
    phone = pulled(client)
    entry, revision = record(client, phone, books)
    client.delete(f"/api/transactions/{entry}")
    changed = send(client, phone, {"do": "change", "id": entry, "based_on": revision, "form": spend(books)})
    assert changed["status"] == "gone"
    assert send(client, phone, {"do": "delete", "id": entry, "based_on": revision})["status"] == "done"


def test_what_the_rules_refuse_leaves_nothing_behind(client, books):
    phone = pulled(client)
    entry, revision = record(client, phone, books)
    phone.pull()
    before = {name: dict(rows) for name, rows in phone.tables.items()}
    asha = client.post("/api/contacts/", json={"name": "Asha"}).json()["id"]
    phone.pull()
    before = {name: dict(rows) for name, rows in phone.tables.items()}
    lend = {
        "kind": "transfer",
        "date": str(local_today()),
        "rows": [
            {"choice": asha, "side": "debit", "amount": "5"},
            {"choice": books["hdfc"], "side": "credit", "amount": "5"},
        ],
    }
    unbalanced = spend(books)
    unbalanced["rows"][0]["amount"] = "1"
    too_much = [{"envelope_id": books["treats"], "amount": "5000"}]
    taken = {"date": str(local_today()), "from_envelope_id": books["rent"], "amount": "5"}
    for action, words in (
        ({"do": "record", "id": str(uuid4()), "form": unbalanced}, ""),
        ({"do": "record", "id": str(uuid4()), "form": {**spend(books), "date": None}}, "day"),
        ({"do": "record", "id": str(uuid4()), "form": lend}, "online"),
        ({"do": "record", "id": str(uuid4()), "form": spend(books, payee_contact=asha)}, "online"),
        ({"do": "record", "id": entry, "form": spend(books)}, "already"),
        ({"do": "change", "id": entry, "based_on": revision, "form": lend}, "online"),
        ({"do": "envelopes", "id": entry, "based_on": revision, "parts": too_much}, ""),
        ({"do": "move", "id": str(uuid4()), "move": taken}, "short"),
        ({"do": "move", "id": str(uuid4()), "move": {**taken, "date": None}}, "day"),
    ):
        key = str(uuid4())
        sent = send(client, phone, action, key)
        assert sent["status"] == "refused" and words in sent["reason"], (action, sent)
        # A refusal is not remembered: put right, or the account reopened, the same change may be sent again.
        assert send(client, phone, action, key)["status"] == "refused"
    phone.pull()
    assert phone.tables == before


def test_an_entry_with_a_person_on_it_is_changed_online(client, books):
    asha = client.post("/api/contacts/", json={"name": "Asha"}).json()["id"]
    lent = client.post(
        f"/api/contacts/{asha}/transfers",
        json={"direction": "sent", "purpose": "loan", "amount": "50", "account_id": books["hdfc"]},
    )
    assert lent.status_code == 201, lent.text
    phone = pulled(client)
    entry = next(d["transaction_id"] for d in phone.tables["dealings"].values())
    for action in ({"do": "change", "form": spend(books)}, {"do": "delete"}, {"do": "categories", "parts": []}):
        assert send(client, phone, {**action, "id": entry, "based_on": phone.revision})["status"] == "refused", action


def test_books_erased_since_are_not_written_to(client, books):
    phone = pulled(client)
    phone.epoch = "0" * 32
    assert send(client, phone, {"do": "record", "id": str(uuid4()), "form": spend(books)})["status"] == "reset"


def test_every_change_is_one_commit_with_its_receipt(client, books, monkeypatch):
    """A change saved without its receipt would be made twice when its answer is lost."""
    phone = pulled(client)
    entry, revision = record(client, phone, books)
    commits = []
    commit = Session.commit
    monkeypatch.setattr(Session, "commit", lambda self: (commits.append(1), commit(self))[1])
    today = str(local_today())
    for action in (
        {"do": "record", "id": str(uuid4()), "form": spend(books)},
        {"do": "change", "id": entry, "form": spend(books, "3")},
        {"do": "categories", "id": entry, "parts": []},
        {"do": "envelopes", "id": entry, "parts": []},
        {"do": "move", "id": str(uuid4()), "move": {"date": today, "to_envelope_id": books["rent"], "amount": "5"}},
        {"do": "delete", "id": entry},
    ):
        commits.clear()
        sent = send(client, phone, {"based_on": revision, **action})
        assert sent["status"] == "done", (action, sent)
        assert len(commits) == 1, action
        revision = sent["revision"]


@pytest.mark.parametrize("seed", range(6))
def test_two_phones_and_the_web_end_with_the_same_books(client, books, seed):
    """Each phone keeps a queue, sends it at odd moments, loses answers and sends again; the web changes things too."""
    dice = random.Random(seed)
    phones = [pulled(client), pulled(client)]
    queues: list[list[dict]] = [[], []]
    mine: list[dict[str, int]] = [{}, {}]  # what this phone's next change to an entry is based on
    made: dict[str, str] = {}  # entries this test knows were recorded and not deleted, and the payee last accepted
    moved: set[str] = set()
    keys_done: set[str] = set()
    lost: list[str] = []

    def act(n: int) -> None:
        phone, today = phones[n], local_today() - timedelta(days=dice.randrange(5))
        known = [e for e, t in phone.tables["transactions"].items() if t["payee"] in {"a", "b", "c", "d"}]
        known += [q["action"]["id"] for q in queues[n] if q["action"]["do"] == "record"]
        kind = dice.choice(["record", "record", "change", "change", "delete", "move"])
        payee, amount = dice.choice("abcd"), str(dice.randrange(1, 90))
        form = {**spend(books, amount, payee), "date": str(today)}
        if kind == "record" or (kind in ("change", "delete") and not known):
            action = {"do": "record", "id": str(uuid4()), "form": form}
        elif kind == "move":
            to = dice.choice([books["rent"], books["treats"]])
            action = {
                "do": "move",
                "id": str(uuid4()),
                "move": {"date": str(today), "to_envelope_id": to, "amount": amount},
            }
        else:
            entry = dice.choice(known)
            based = mine[n].get(entry, phone.revision)
            action = {"do": kind, "id": entry, "based_on": based} | ({"form": form} if kind == "change" else {})
        queues[n].append({"key": str(uuid4()), "action": action})

    def flush(n: int) -> None:
        phone = phones[n]
        while queues[n]:
            item = queues[n][0]
            action = item["action"]
            if "based_on" in action:
                action["based_on"] = max(action["based_on"], mine[n].get(action["id"], 0))
            sent = send(client, phone, action, item["key"])
            if item["key"] in keys_done:
                assert sent["status"] == "done", "a change that was made was answered differently the second time"
            assert sent["status"] in {"done", "clash", "gone"}, (action, sent)
            if sent["status"] == "done" and item["key"] not in keys_done:
                keys_done.add(item["key"])
                if action["do"] == "delete":
                    made.pop(action["id"], None)
                elif action["do"] == "move":
                    moved.add(action["id"])
                else:
                    made[action["id"]] = action["form"]["payee"]
            if dice.random() < 0.3:  # the answer is lost: the change stays in the queue, and goes again next time
                lost.append(item["key"])
                return
            if sent["status"] == "done" and action["do"] in {"record", "change"}:
                mine[n][action["id"]] = sent["revision"]
            queues[n].pop(0)

    for _ in range(45):
        n = dice.randrange(2)
        roll = dice.random()
        if roll < 0.5:
            act(n)
        elif roll < 0.75:
            flush(n)
        elif roll < 0.9:
            phones[n].pull()
        elif made:  # the web
            entry = dice.choice(sorted(made))
            changed = client.patch(f"/api/transactions/{entry}", json={"payee": "web"})
            if changed.status_code == 200:
                made[entry] = "web"
    while any(queues):
        for n in (0, 1):
            flush(n)
    fresh = pulled(client)
    for phone in phones:
        phone.pull()
        assert phone.tables == fresh.tables
    recorded = {e: t["payee"] for e, t in fresh.tables["transactions"].items() if t["payee"] in {*"abcd", "web"}}
    assert recorded == made
    assert {m for m, row in fresh.tables["moves"].items() if row["transaction_id"] is None} == moved
    assert lost and made, "the history was too quiet to prove anything"
