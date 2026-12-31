"""What a phone sends (`POST /api/sync`): made once, through the ordinary rules, and never over someone else's change."""

import random
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlmodel import Session

from finode.clock import local_today
from finode.repositories.sync import SyncRepository
from tests.api.test_sync import Phone
from tests.books import category, new_envelope, post_account
from tests.svc import services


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


def send(client, phone: Phone, action: dict, key: str | None = None, made: datetime | None = None) -> dict:
    body: dict = {"epoch": phone.epoch, "key": key or str(uuid4()), "action": action}
    if made is not None:
        body["made"] = made.isoformat()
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
    assert phone.tables["transactions"][UUID(entry).hex]["payee"] == "Market"
    assert send(client, phone, {"do": "delete", "id": entry, "based_on": revision})["status"] == "done"
    phone.pull()
    assert UUID(entry).hex not in phone.tables["transactions"]


def again(sent: dict) -> dict:
    """What the same change is answered when it is sent once more: the same, but for where the books stood before it."""
    return {**sent, "before": None}


@pytest.mark.parametrize("deleted", [False, True])
def test_a_change_sent_twice_is_made_once(client, books, deleted):
    phone = pulled(client)
    action = {"do": "record", "id": str(uuid4()), "form": spend(books)}
    first = send(client, phone, action, "the-same-key")
    if deleted:  # even when the entry is gone since: it is not recorded again
        client.delete(f"/api/transactions/{action['id']}")
    assert send(client, phone, action, "the-same-key") == again(first)
    phone.pull()
    assert (UUID(action["id"]).hex in phone.tables["transactions"]) != deleted
    move = {"do": "move", "id": str(uuid4()), "move": {"date": str(local_today()), "to_envelope_id": books["rent"]}}
    move["move"]["amount"] = "40"
    assert send(client, phone, move, "a-move-key")["revision"] == send(client, phone, move, "a-move-key")["revision"]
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
    before = deepcopy(phone.tables)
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


ON_AN_ENTRY = {
    "changed": lambda b: {"do": "change", "form": spend(b, "999")},
    "deleted": lambda b: {"do": "delete"},
    "its envelopes": lambda b: {"do": "envelopes", "parts": [{"envelope_id": b["treats"], "amount": "3"}]},
    "its categories": lambda b: {"do": "categories", "parts": []},
}


@pytest.mark.parametrize("later", [True, False])
@pytest.mark.parametrize("here", ON_AN_ENTRY)
@pytest.mark.parametrize("there", [*ELSEWHERE, "deleted"])
def test_the_latest_of_two_changes_to_an_entry_stands(client, books, here, there, later):
    phone = pulled(client)
    entry, revision = record(client, phone, books, tags=["trip"])
    if there == "deleted":
        assert client.delete(f"/api/transactions/{entry}").status_code == 204
    else:
        assert ELSEWHERE[there](client, books, entry).status_code == 200
    phone.pull()
    before = deepcopy(phone.tables)
    made = datetime.now(UTC) if later else datetime.now(UTC) - timedelta(minutes=30)
    sent = send(client, phone, {**ON_AN_ENTRY[here](books), "id": entry, "based_on": revision}, made=made)
    assert sent["status"] == "done", sent
    phone.pull()
    stands = later and (there != "deleted" or here == "changed")
    assert (sent["revision"] is not None) == stands
    assert stands or phone.tables == before
    if stands:
        assert (UUID(entry).hex in phone.tables["transactions"]) == (here != "deleted")


def test_when_it_was_made_counts_and_not_when_it_arrived(client, books):
    """Two phones offline: the one that comes back last changed the entry first."""
    one, two = pulled(client), pulled(client)
    entry, revision = record(client, one, books)
    now = datetime.now(UTC)

    def change(phone, amount, minutes):
        action = {"do": "change", "id": entry, "based_on": revision, "form": spend(books, amount)}
        return send(client, phone, action, made=now - timedelta(minutes=minutes))["revision"]

    assert change(one, "20", 10) is not None
    assert change(two, "30", 20) is None
    one.pull()
    lines = [p for p in one.tables["postings"].values() if p["transaction_id"] == entry]
    assert {Decimal(p["amount"]) for p in lines} == {20}
    assert change(two, "40", 5) is not None
    # A clock far ahead counts as now, so a change made after it still stands.
    assert change(one, "50", -600) is not None
    assert change(two, "60", 0) is None
    ahead = {"do": "change", "id": entry, "based_on": revision, "form": spend(books, "70")}
    assert send(client, two, ahead, made=datetime.now(UTC))["revision"] is not None


def test_a_change_made_knowing_the_last_one_stands_whatever_the_clock_says(client, books):
    phone = pulled(client)
    entry, _ = record(client, phone, books)
    client.patch(f"/api/transactions/{entry}", json={"payee": "Other"})
    phone.pull()
    action = {"do": "change", "id": entry, "based_on": phone.revision, "form": spend(books, "8")}
    assert send(client, phone, action, made=datetime.now(UTC) - timedelta(days=1))["revision"] is not None


def test_a_merge_is_no_change_to_the_entry(client, books):
    phone = pulled(client)
    entry, revision = record(client, phone, books)
    other = category(client, "Eating out")["id"]
    earlier = datetime.now(UTC) - timedelta(minutes=5)
    merged(client, "categories", books["food"], other)
    action = {"do": "change", "id": entry, "based_on": revision, "form": spend(books, "70")}
    assert send(client, phone, action, made=earlier)["revision"] is not None
    phone.pull()
    lines = [p for p in phone.tables["postings"].values() if p["transaction_id"] == entry]
    assert {p["account_id"] for p in lines} == {books["hdfc"], other}


def test_what_is_deleted_elsewhere_has_nothing_left_to_change(client, books):
    phone = pulled(client)
    now = datetime.now(UTC)
    action = {"do": "change_account", "id": str(uuid4()), "change": {"name": "X"}, "date": str(local_today())}
    assert send(client, phone, {**action, "entry_id": str(uuid4())}, made=now) == {
        "status": "done",
        "revision": None,
        "before": None,
        "reason": None,
    }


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
        ({"do": "record", "id": str(uuid4()), "form": {**lend, "tags": ["trip"]}}, "tags"),
        ({"do": "record", "id": entry, "form": lend}, "already"),
        ({"do": "record", "id": entry, "form": spend(books)}, "already"),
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


def test_books_erased_since_are_not_written_to(client, books):
    phone = pulled(client)
    phone.epoch = "0" * 32
    assert send(client, phone, {"do": "record", "id": str(uuid4()), "form": spend(books)})["status"] == "reset"


def merged(client, what: str, source: str, target: str) -> None:
    response = client.post(f"/api/{what}/{source}/merge", json={"into": target})
    assert response.status_code == 200, response.text


def split_of(phone: Phone, entry: str) -> dict[str, str]:
    """What an entry's move takes from each envelope."""
    move = next(m["id"] for m in phone.tables["moves"].values() if m["transaction_id"] == entry)
    return {x["envelope_id"]: Decimal(x["amount"]) for x in phone.tables["legs"].values() if x["move_id"] == move}


def test_a_change_follows_what_was_merged_since(client, session, books):
    """Recorded on the phone on an account, a category and an envelope that were merged before it was sent, twice over."""
    accounts = {a["name"]: a["id"] for a in client.get("/api/accounts/").json()}
    bank, last = (
        post_account(client, {"name": name, "parent_id": accounts["Assets"]}).json()["id"] for name in ("Bank", "Last")
    )
    snacks, meals = category(client, "Snacks")["id"], category(client, "Meals")["id"]
    fun = new_envelope(client, "Fun")["id"]
    phone = pulled(client)
    old, _ = record(client, phone, {**books, "hdfc": last, "food": meals})
    phone.pull()
    based_on = phone.revision
    merged(client, "accounts", bank, books["cash"])
    merged(client, "accounts", books["cash"], last)
    merged(client, "categories", snacks, books["food"])
    merged(client, "categories", books["food"], meals)
    merged(client, "envelopes", fun, books["treats"])

    entry, revision = record(client, phone, {**books, "hdfc": bank, "food": snacks})
    phone.pull()
    lines = {p["account_id"] for p in phone.tables["postings"].values() if p["transaction_id"] == entry}
    assert lines == {last, meals}
    changed = {"do": "change", "id": entry, "based_on": revision, "form": spend({**books, "hdfc": books["cash"]}, "80")}
    assert send(client, phone, changed)["status"] == "done"

    # Two parts that meet in one are one. The entry itself was not touched by the merges, so nothing clashes.
    parts = [{"category_id": snacks, "amount": "30"}, {"category_id": meals, "amount": "20"}]
    sent = send(client, phone, {"do": "categories", "id": old, "based_on": based_on, "parts": parts})
    assert sent["status"] == "done", sent
    parts = [{"envelope_id": fun, "amount": "30"}, {"envelope_id": books["treats"], "amount": "20"}]
    sent = send(client, phone, {"do": "envelopes", "id": old, "based_on": sent["revision"], "parts": parts})
    assert sent["status"] == "done", sent
    move = {"date": str(local_today()), "to_envelope_id": fun, "amount": "10"}
    assert send(client, phone, {"do": "move", "id": str(uuid4()), "move": move})["status"] == "done"
    phone.pull()
    lines = {p["account_id"]: p["amount"] for p in phone.tables["postings"].values() if p["transaction_id"] == old}
    assert Decimal(lines[meals]) == 50
    assert split_of(phone, old)[books["treats"]] == -50
    assert services(session).reports.trial_balance().balanced


def test_a_merge_that_leaves_no_sense_in_a_change_or_moved_its_entry(client, books):
    phone = pulled(client)
    entry, revision = record(client, phone, books)
    phone.pull()
    merged(client, "accounts", books["hdfc"], books["cash"])
    merged(client, "envelopes", books["rent"], books["treats"])
    between = {
        "kind": "transfer",
        "date": str(local_today()),
        "rows": [
            {"choice": books["cash"], "side": "debit", "amount": "10"},
            {"choice": books["hdfc"], "side": "credit", "amount": "10"},
        ],
    }
    move = {"date": str(local_today()), "from_envelope_id": books["rent"], "to_envelope_id": books["treats"]}
    for action in ({"do": "record", "form": between}, {"do": "move", "move": {**move, "amount": "1"}}):
        sent = send(client, phone, {**action, "id": str(uuid4())})
        assert sent["status"] == "refused" and sent["reason"], sent

    # The merge moved this one: the person is asked, and what they then want follows the merge.
    change = {"do": "change", "id": entry, "based_on": revision, "form": spend(books, "70")}
    assert send(client, phone, change)["status"] == "clash"
    phone.pull()
    assert send(client, phone, {**change, "based_on": phone.revision})["status"] == "done"
    phone.pull()
    lines = {p["account_id"] for p in phone.tables["postings"].values() if p["transaction_id"] == entry}
    assert lines == {books["cash"], books["food"]}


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
        known = [t["id"] for t in phone.tables["transactions"].values() if t["payee"] in {"a", "b", "c", "d"}]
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
    recorded = {t["id"]: t["payee"] for t in fresh.tables["transactions"].values() if t["payee"] in {*"abcd", "web"}}
    assert recorded == made
    assert {row["id"] for row in fresh.tables["moves"].values() if row["transaction_id"] is None} == moved
    assert lost and made, "the history was too quiet to prove anything"


# ---- accounts, categories, envelopes and tags --------------------------------------------------------------------------


def account_action(do: str, which: str, day=None, **extra) -> dict:
    day = str(day or local_today())
    return {"do": do, "id": which, "date": day, "entry_id": str(uuid4()), **extra}


NEW = {
    "account": lambda name: account_action("add_account", str(uuid4()), account={"name": name, "type": "assets.cash"}),
    "category": lambda name: {
        "do": "add_category",
        "id": str(uuid4()),
        "category": {"name": name, "kind": "expense", "icon": "gift"},
    },
    "envelope": lambda name: {"do": "add_envelope", "id": str(uuid4()), "envelope": {"name": name}},
}


def test_an_entry_goes_on_what_the_phone_added_before_it(client, books):
    phone = pulled(client)
    days_ago = local_today() - timedelta(days=3)
    bank = account_action("add_account", str(uuid4()), days_ago, account={"name": "Axis", "type": "assets.cash"})
    bank["account"]["balance"] = "900"
    pets, vet = NEW["envelope"]("Pets"), NEW["category"]("Vet")
    for action in (bank, pets, vet):
        assert send(client, phone, action)["status"] == "done"
    paid = [{"envelope_id": pets["id"], "amount": "40"}]
    record(client, phone, {**books, "food": vet["id"], "hdfc": bank["id"]}, amount="40", envelopes=paid)
    phone.pull()
    opened = phone.tables["transactions"][UUID(bank["entry_id"]).hex]
    assert (opened["date"], opened["payee"]) == (str(days_ago), "Opening balance")
    assert Decimal(client.get(f"/api/accounts/{bank['id']}").json()["balance"]) == 860
    assert Decimal(client.get(f"/api/views/envelope/{pets['id']}").json()["envelope"]["balance"]) == -40


@pytest.mark.parametrize("what", NEW)
def test_the_same_one_added_on_two_phones_is_one(client, session, books, what):
    first, second = pulled(client), pulled(client)
    mine, theirs = NEW[what]("Travel"), NEW[what]("TRAVEL")
    assert send(client, first, mine)["status"] == "done"
    assert send(client, second, theirs)["status"] == "done"
    second.pull()
    table = second.tables["envelopes" if what == "envelope" else "accounts"]
    assert UUID(mine["id"]).hex in table and UUID(theirs["id"]).hex not in table
    # What the second phone went on to do with its own goes to the one there is.
    use = {
        "account": {**books, "hdfc": theirs["id"]},
        "category": {**books, "food": theirs["id"]},
        "envelope": books,
    }[what]
    paid = {"envelopes": [{"envelope_id": theirs["id"], "amount": "5"}]} if what == "envelope" else {}
    record(client, second, use, amount="5", **paid)
    second.pull()
    rows, column = ("legs", "envelope_id") if what == "envelope" else ("postings", "account_id")
    assert [r for r in second.tables[rows].values() if r[column] == mine["id"]]
    # Its own later changes to it are not made to the one that was there before.
    gone = {"date": str(local_today()), "entry_id": str(uuid4()), "move_id": str(uuid4()), "change": {"name": "Trips"}}
    assert send(client, second, {**gone, "do": f"change_{what}", "id": theirs["id"]})["status"] == "gone"
    removing = "delete_account" if what == "account" else f"remove_{what}"
    assert send(client, second, {**gone, "do": removing, "id": theirs["id"]})["status"] == "done"
    second.pull()
    assert table[UUID(mine["id"]).hex]["name"] == "Travel"
    assert services(session).reports.trial_balance().balanced


def test_a_second_account_with_money_in_it_is_the_contacts_to_sort_out(client, books):
    phone = pulled(client)
    again = account_action("add_account", str(uuid4()), account={"name": "HDFC", "type": "assets.cash", "balance": "5"})
    sent = send(client, phone, again)
    assert (sent["status"], sent["reason"]) == ("refused", "Assets already has an account called 'HDFC'!")


def test_a_balance_is_what_the_phone_said_on_its_day(client, books):
    """Sent two days later, with an entry made in between: the account held 4,000 then, so it holds 3,900 now."""
    phone = pulled(client)
    then = local_today() - timedelta(days=2)
    opening = next(t for t in client.get("/api/transactions/").json() if t["payee"] == "Opening balance")
    client.patch(f"/api/transactions/{opening['id']}", json={"date": str(then - timedelta(days=5))})
    record(client, phone, books)
    change = account_action("change_account", books["hdfc"], then, change={"balance": "4000"})
    assert send(client, phone, change)["status"] == "done"
    assert Decimal(client.get(f"/api/accounts/{books['hdfc']}").json()["balance"]) == 3900


def test_only_what_the_contact_changed_is_changed(client, books):
    phone = pulled(client)
    client.patch(f"/api/accounts/{books['hdfc']}", json={"details": "from the web"})
    assert (
        send(client, phone, account_action("change_account", books["hdfc"], change={"name": "Bank"}))["status"]
        == "done"
    )
    account = client.get(f"/api/accounts/{books['hdfc']}").json()
    assert (account["name"], account["details"]) == ("Bank", "from the web")


def test_what_was_deleted_elsewhere_is_gone(client, books):
    phone = pulled(client)
    nothing = str(uuid4())
    day = {"date": str(local_today()), "entry_id": str(uuid4()), "move_id": str(uuid4())}
    for do, expected in {
        "change_account": "gone",
        "close_account": "gone",
        "reopen_account": "gone",
        "delete_account": "done",
        "change_category": "gone",
        "reopen_category": "gone",
        "remove_category": "done",
        "change_envelope": "gone",
        "remove_envelope": "done",
        "merge_envelope": "done",
    }.items():
        action = {"do": do, "id": nothing, "change": {"name": "X"}, "into": books["rent"], **day}
        assert send(client, phone, action)["status"] == expected, do
    assert send(client, phone, {"do": "rename_tag", "tag": "none", "name": "some"})["status"] == "gone"
    assert send(client, phone, {"do": "delete_tag", "tag": "none"})["status"] == "done"


def test_each_of_these_is_one_commit_with_its_receipt(client, books, monkeypatch):
    phone = pulled(client)
    record(client, phone, books, tags=["trip"])
    account, category_, envelope = (NEW[what]("New") for what in NEW)
    account["account"]["balance"] = "10"
    twins = [NEW["category"]("new"), NEW["envelope"]("new")]
    day = {"date": str(local_today()), "entry_id": str(uuid4()), "move_id": str(uuid4())}
    commits = []
    commit = Session.commit
    monkeypatch.setattr(Session, "commit", lambda self: (commits.append(1), commit(self))[1])
    for action in (
        account,
        category_,
        envelope,
        *twins,
        {"do": "change_account", "id": account["id"], "change": {"name": "Newer", "balance": "0"}},
        {"do": "close_account", "id": account["id"]},
        {"do": "reopen_account", "id": account["id"]},
        {"do": "change_category", "id": category_["id"], "change": {"tint": "blue"}},
        {"do": "remove_category", "id": books["food"]},
        {"do": "reopen_category", "id": books["food"]},
        {"do": "remove_category", "id": category_["id"]},
        {"do": "delete_account", "id": books["cash"]},
        {"do": "move", "id": str(uuid4()), "move": {"to_envelope_id": envelope["id"], "amount": "5", **day}},
        {"do": "change_envelope", "id": envelope["id"], "change": {"name": "Newer"}},
        {"do": "merge_envelope", "id": envelope["id"], "into": books["rent"]},
        {"do": "remove_envelope", "id": books["rent"]},
        {"do": "remove_envelope", "id": books["treats"]},
        {"do": "rename_tag", "tag": "trip", "name": "goa"},
        {"do": "delete_tag", "tag": "goa"},
    ):
        commits.clear()
        key = str(uuid4())
        sent = send(client, phone, {**day, "entry_id": str(uuid4()), **action}, key)
        assert sent["status"] == "done", (action, sent)
        assert len(commits) == 1, action
        assert send(client, phone, {**day, "entry_id": str(uuid4()), **action}, key) == again(sent), "made twice"


def test_what_a_phone_calls_opening_balances_is_followed(client, session):
    """The first balance makes the Opening Balances account, on a phone too: an entry on it that is changed there before the
    phone has seen the server's names it by the phone's id."""
    client.get("/api/accounts/")
    phone = pulled(client)
    called = str(uuid4())

    def opens(name: str) -> tuple[str, str]:
        added = account_action(
            "add_account", str(uuid4()), account={"name": name, "type": "assets.cash", "balance": "10"}
        )
        assert send(client, phone, {**added, "opening_id": called})["status"] == "done"
        return added["id"], added["entry_id"]

    for name in ("Purse", "Jar"):  # the account is made under that id; then there is one
        account, entry = opens(name)
    assert client.get("/api/accounts/").json()
    phone.pull()
    assert UUID(called).hex in phone.tables["accounts"]

    called, real = str(uuid4()), called  # another phone, which had not seen it either
    for name in ("Tin", "Box"):
        account, entry = opens(name)
        rows = [
            {"choice": account, "side": "debit", "amount": "12"},
            {"choice": called, "side": "credit", "amount": "12"},
        ]
        form = {"kind": "other", "date": str(local_today()), "payee": "Opening balance", "rows": rows}
        sent = send(client, phone, {"do": "change", "id": entry, "based_on": 10**9, "form": form})
        assert sent["status"] == "done", sent
    phone.pull()
    lines = [p for p in phone.tables["postings"].values() if p["account_id"] == real]
    assert sorted(Decimal(p["amount"]) for p in lines) == [10, 10, 12, 12]
    assert services(session).reports.trial_balance().balanced


def later(client, phone, action) -> dict:
    return send(client, phone, action, made=datetime.now(UTC))


def lines_of(phone: Phone, entry: str) -> dict[str, Decimal]:
    return {
        p["account_id"]: Decimal(p["amount"]) for p in phone.tables["postings"].values() if p["transaction_id"] == entry
    }


@pytest.mark.parametrize("used", [True, False])
def test_spending_on_what_was_removed_elsewhere_waits_to_be_sorted(client, books, used):
    """A category and an envelope removed on the web while the phone was offline: closed with history, deleted without."""
    phone = pulled(client)
    if used:
        record(client, phone, books, envelopes=[{"envelope_id": books["treats"], "amount": "5"}])
    gone = {"date": str(local_today()), "move_id": str(uuid4())}
    for what, one in (("category", "food"), ("envelope", "treats")):
        assert send(client, phone, {**gone, "do": f"remove_{what}", "id": books[one]})["status"] == "done"
    parts = [{"envelope_id": books["treats"], "amount": "60"}, {"envelope_id": books["rent"], "amount": "40"}]
    entry = str(uuid4())
    action = {"do": "record", "id": entry, "form": spend(books, envelopes=parts)}
    assert send(client, phone, action)["status"] == "refused"
    assert later(client, phone, action)["status"] == "done"
    phone.pull()
    expenses = next(a["id"] for a in phone.tables["accounts"].values() if a["name"] == "Expenses")
    assert lines_of(phone, entry) == {expenses: 100, books["hdfc"]: 100}
    assert Decimal(split_of(phone, entry)[books["rent"]]) == -40


def test_spending_from_an_account_closed_elsewhere_opens_it_again(client, books):
    phone = pulled(client)
    assert client.post(f"/api/accounts/{books['cash']}/close").status_code == 200
    entry = str(uuid4())
    action = {"do": "record", "id": entry, "form": spend({**books, "hdfc": books["cash"]})}
    assert later(client, phone, action)["status"] == "done"
    phone.pull()
    assert phone.tables["accounts"][UUID(books["cash"]).hex]["closed_on"] is None
    assert lines_of(phone, entry)[books["cash"]] == 100


def test_what_no_longer_fits_is_let_go_unless_it_is_money(client, books):
    phone = pulled(client)
    entry, revision = record(client, phone, books)
    client.put(f"/api/entries/{entry}", json=spend(books, "7"))
    category(client, "Taken")
    before = deepcopy(pulled(client).tables)
    parts = [{"envelope_id": books["rent"], "amount": "50"}]
    for action in (
        {"do": "envelopes", "id": entry, "based_on": revision, "parts": parts},
        {"do": "change_category", "id": books["food"], "change": {"name": "Taken"}},
        {"do": "close_account", "id": books["hdfc"], "date": str(local_today())},
        {"do": "delete_account", "id": books["hdfc"]},
        {
            "do": "move",
            "id": str(uuid4()),
            "move": {"date": str(local_today()), "to_envelope_id": str(uuid4()), "amount": "5"},
        },
    ):
        answer = later(client, phone, action)
        assert (answer["status"], answer["revision"]) == ("done", None), (action, answer)
    assert pulled(client).tables == before
    lost = {"do": "record", "id": str(uuid4()), "form": spend({**books, "hdfc": str(uuid4())})}
    assert later(client, phone, lost)["status"] == "refused"


def test_an_account_closed_elsewhere_is_open_again_when_money_moved_in_it(client, books):
    """What a phone did in an account before it heard that it was closed: kept, in an account that is open again."""
    phone = pulled(client)
    who = str(uuid4())
    assert later(client, phone, {"do": "add_contact", "id": who, "contact": {"name": "Asha"}})["status"] == "done"
    lent = {
        "kind": "transfer",
        "date": str(local_today()),
        "rows": [
            {"choice": who, "side": "debit", "amount": "50"},
            {"choice": books["hdfc"], "side": "credit", "amount": "50"},
        ],
    }
    assert later(client, phone, {"do": "record", "id": str(uuid4()), "form": lent})["status"] == "done"
    cash, today = books["cash"], str(local_today())
    paid = {"direction": "received", "amount": "20", "date": today, "account_id": cash}
    share = {"kind": "income", "account_id": cash, "contacts": [{"contact_id": who, "theirs": "5"}]}
    income = {"kind": "income", "date": today, "payee": "Client", "total": "10", "share": share}
    steps = [
        {"do": "settle", "id": str(uuid4()), "contact_id": who, "settlement": paid},
        {"do": "record", "id": str(uuid4()), "form": income},
        {"do": "change_account", "id": cash, "date": today, "entry_id": str(uuid4()), "change": {"balance": "7"}},
    ]
    for step in steps:
        held = Decimal(client.get(f"/api/accounts/{cash}").json()["balance"])
        if held:
            back = {"choice": cash, "side": "credit", "amount": str(held)}, {"choice": books["hdfc"], "side": "debit"}
            rows = [back[0], {**back[1], "amount": str(held)}]
            assert client.post("/api/entries", json={"kind": "transfer", "rows": rows}).status_code == 201
        assert client.post(f"/api/accounts/{cash}/close").status_code == 200
        assert later(client, phone, step)["status"] == "done", step
        assert client.get(f"/api/accounts/{cash}").json()["closed_on"] is None
    assert Decimal(client.get(f"/api/accounts/{cash}").json()["balance"]) == 7


def test_a_debt_let_go_on_a_category_closed_elsewhere_waits(client, books):
    phone = pulled(client)
    who = str(uuid4())
    later(client, phone, {"do": "add_contact", "id": who, "contact": {"name": "Asha"}})
    opening = {"direction": "receivable", "amount": "50", "date": str(local_today())}
    later(client, phone, {"do": "open_balance", "id": str(uuid4()), "contact_id": who, "opening": opening})
    assert client.post(f"/api/categories/{books['food']}/close").status_code == 200
    forgive = {"direction": "receivable", "amount": "50", "date": str(local_today()), "category_id": books["food"]}
    entry = str(uuid4())
    sent = later(client, phone, {"do": "forgive", "id": entry, "contact_id": who, "forgive": forgive})
    assert sent["status"] == "done", sent
    kept = client.get(f"/api/transactions/{entry}/categories").json()
    assert Decimal(kept["left"]) == 50 and kept["parts"] == []


def test_what_cannot_be_kept_is_told_only_when_it_is_money(client, books):
    phone = pulled(client)
    today = str(local_today())
    renamed = {"do": "change_account", "id": books["cash"], "date": today, "entry_id": str(uuid4())}
    assert later(client, phone, {**renamed, "change": {"name": "HDFC"}})["status"] == "done", "the name is taken"
    assert client.get(f"/api/accounts/{books['cash']}").json()["name"] == "Wallet"
    clash = {"do": "add_account", "id": str(uuid4()), "date": today, "entry_id": str(uuid4())}
    account = {"name": "HDFC", "type": "assets.cash", "balance": "5"}
    assert later(client, phone, {**clash, "account": account})["status"] == "refused"


def test_a_change_without_its_receipt_is_never_called_done(client, books, monkeypatch):
    phone = pulled(client)
    monkeypatch.setattr(SyncRepository, "receipt", lambda self, key: None)
    with pytest.raises(RuntimeError, match="without its receipt"):
        send(client, phone, {"do": "record", "id": str(uuid4()), "form": spend(books)})
