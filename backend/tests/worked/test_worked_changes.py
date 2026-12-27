"""shared/examples/worked/changes.json: what each change a person can make on a phone does to the books. A phone shows a change
before the server has it, so it must do to its own rows what the server will do to the real ones: one change after
another on the `household` books, and after each what the entry or the move it named has become.

After a change to a rule: `make worked-examples`, and read the difference before you commit it."""

import json
import os
from decimal import Decimal
from uuid import UUID, uuid5

import pytest

from tests.data.test_backup import rich  # noqa: F401  (a ledger that uses every feature)
from tests.paths import SHARED

from .books import BOOKS
from .clock import freeze

FILE = SHARED / "examples" / "worked" / "changes.json"
# What a change to an entry is based on, the test adds: the examples leave it out.
ON_AN_ENTRY = {"change", "delete", "categories", "envelopes"}
NAMES = UUID("6f0d2c1e-9b7a-4c55-8a51-2f4e6d8c0b13")


def _id(name: str) -> str:
    return str(uuid5(NAMES, name))


def _steps(rows: dict[str, list[dict]]) -> list[tuple[str, dict]]:
    """The changes, in order: what each is about, and the action as a phone sends it (without `based_on`)."""
    types = {"assets.cash", "liabilities.cards", "assets.investment", "liabilities.loan", None}
    accounts = {
        a["name"]: a["id"]
        for a in rows["accounts"]
        if a["contact_id"] is None and a["system_key"] is None and a["type"] in types
    }
    envelopes = {e["name"]: e["id"] for e in rows["envelopes"]}
    by_payee = {(t["payee"], t["date"]): t["id"] for t in rows["transactions"]}
    hdfc, visa, fund, loan = (accounts[n] for n in ("HDFC", "Visa", "Index fund", "Home Loan"))
    food, groceries, emi, salary, rent = (accounts[n] for n in ("Food", "Groceries", "EMI", "Salary", "Rent"))
    shop, home, spare = envelopes["Shop"], envelopes["Home"], envelopes["Spare"]

    def form(kind: str, to: list, source: list, **extra) -> dict:
        lines = [(side, *line) for side, side_lines in (("debit", to), ("credit", source)) for line in side_lines]
        return {
            "kind": kind,
            "date": "2026-09-10",
            "rows": [
                {"choice": choice, "side": side, "amount": amount} | ({"posted_on": posted[0]} if posted else {})
                for side, choice, amount, *posted in lines
            ],
            **extra,
        }

    def record(name: str, *args, **extra) -> dict:
        return {"do": "record", "id": _id(name), "form": form(*args, **extra)}

    def change(entry: str, *args, **extra) -> dict:
        return {"do": "change", "id": entry, "form": form(*args, **extra)}

    def sort(what: str, entry: str, *parts) -> dict:
        name = "category_id" if what == "categories" else "envelope_id"
        return {"do": what, "id": entry, "parts": [{name: part, "amount": amount} for part, amount in parts]}

    def move(name: str, amount: str, to: str | None = None, source: str | None = None, **extra) -> dict:
        ends = {"from_envelope_id": source, "to_envelope_id": to}
        return {"do": "move", "id": _id(name), "move": {"date": "2026-09-10", "amount": amount, **ends, **extra}}

    def on_account(do: str, which: str, day: str = "2026-09-10", entry: str | None = None, **extra) -> dict:
        dated = {"date": day, "entry_id": _id(entry)} if entry else {"date": day} if do == "close_account" else {}
        return {"do": do, "id": which, **dated, **extra}

    def on_envelope(do: str, which: str, **extra) -> dict:
        return {"do": do, "id": which, **extra}

    def shut(envelope: str, name: str) -> dict:
        return on_envelope("remove_envelope", envelope, date="2026-09-10", move_id=_id(name))

    def remove(category: str) -> dict:
        return {"do": "remove_category", "id": category, "date": "2026-09-10"}

    def paid(*parts) -> dict:
        return {"envelopes": [{"envelope_id": part, "amount": amount} for part, amount in parts]}

    axis, amex, pf, gym, books_, gifts, pets, taxi = map(
        _id, ("axis", "amex", "pf", "gym", "books", "gifts", "pets", "taxi")
    )
    lunch, sip, back = _id("lunch"), _id("sip"), _id("refund")
    tea, card, bill, pay, old = _id("tea"), _id("card"), _id("bill"), _id("pay"), by_payee["DMart", "2026-09-03"]
    return [
        ("spending from the bank, not sorted yet", record("tea", "expense", [(None, "120")], [(hdfc, "120")], payee=" Tea  stall ")),
        ("an envelope pays for part of it", sort("envelopes", tea, (shop, "100"))),
        ("a category for part of it", sort("categories", tea, (food, "80.50"))),
        ("two categories", sort("categories", tea, (food, "80"), (groceries, "40"))),
        ("the amount goes up, the envelope's part stays", change(tea, "expense", [(food, "200")], [(hdfc, "200")], payee="Tea stall")),
        ("the amount goes below the envelope's part", change(tea, "expense", [(food, "90")], [(hdfc, "90")])),
        ("more in envelopes than was spent", sort("envelopes", tea, (shop, "150"), (home, "50.01"))),
        ("two envelopes", sort("envelopes", tea, (shop, "150"), (home, "50"))),
        ("from the bank to the card: what is owed goes to Credit Dues", change(tea, "expense", [(food, "200")], [(visa, "200")])),
        ("spending on a card with tags and a note", record("card", "expense", [(groceries, "75")], [(visa, "75")], tags=["food", "new-tag"], comment="for  the\nparty", related_id=tea)),
        ("its tags change", change(card, "expense", [(groceries, "75")], [(visa, "75")], tags=["new-tag", "goa"])),
        ("paying the card: a transfer", record("bill", "transfer", [(visa, "300")], [(hdfc, "300", "2026-09-12")])),
        ("a transfer takes no envelope", sort("envelopes", bill, (shop, "1"))),
        ("a transfer takes no category", sort("categories", bill, (food, "1"))),
        ("the transfer becomes a loan payment, out of the budget", change(bill, "transfer", [(loan, "300")], [(hdfc, "300")])),
        ("which an envelope can pay for", sort("envelopes", bill, (home, "300"))),
        ("and back into a transfer: the envelope lets go", change(bill, "transfer", [(visa, "300")], [(hdfc, "300")])),
        ("pay into the bank and a fund", record("pay", "income", [(hdfc, "800"), (fund, "200")], [(salary, "1000")], payee="Employer")),
        ("money in can go back to an envelope", sort("envelopes", pay, (home, "50"))),
        ("income across two categories", sort("categories", pay, (salary, "900"), (rent, "100"))),
        ("an expense category on income", sort("categories", pay, (food, "1"))),
        ("money outside the budget", record("interest", "expense", [(emi, "12.34")], [(loan, "12.34")])),
        ("an entry dated ahead", record("ahead", "expense", [(food, "60")], [(hdfc, "60")], date="2026-09-20")),
        ("two sides that differ", record("uneven", "expense", [(food, "60")], [(hdfc, "50")])),
        ("one the web made", change(old, "expense", [(groceries, "260")], [(visa, "260")], payee="DMart")),
        ("filling an envelope", move("fill", "1000", to=home)),
        ("from one envelope to another", move("between", "250.25", to=shop, source=home, note="Party")),
        ("back to Unallocated", move("back", "100", source=home)),
        ("more than it holds", move("too much", "100000", source=home)),
        ("more than it holds, meant", move("meant", "100000", source=home, allow_short=True)),
        ("into a closed envelope", move("closed", "10", to=spare)),
        ("an envelope to itself", move("same", "10", to=shop, source=shop)),
        ("sorted as it is recorded: two categories, two envelopes", record("lunch", "expense", [(food, "300"), (groceries, "100")], [(hdfc, "250"), (visa, "150")], **paid((shop, "350"), (home, "50")))),
        ("changed without a word on envelopes: they stay", change(lunch, "expense", [(food, "450")], [(hdfc, "450")])),
        ("changed with its envelopes", change(lunch, "expense", [(food, "90")], [(hdfc, "90")], **paid((shop, "40")))),
        ("changed to no envelope", change(lunch, "expense", [(food, "90")], [(hdfc, "90")], **paid())),
        ("partly from outside the budget: an envelope covers only what left it", record("part", "expense", [(food, "500")], [(hdfc, "200"), (fund, "300")], **paid((shop, "201")))),
        ("out of the budget into a fund, from an envelope", record("sip", "transfer", [(fund, "500")], [(hdfc, "500")], **paid((home, "500")))),
        ("a move inside the budget takes no envelope", change(sip, "transfer", [(visa, "500")], [(hdfc, "500")], **paid((home, "500")))),
        ("a refund given back to its envelope", record("refund", "income", [(hdfc, "80")], [(None, "80")], **paid((shop, "80")))),
        ("a closed envelope", record("shut", "expense", [(food, "10")], [(hdfc, "10")], **paid((spare, "10")))),
        ("the same envelope twice adds up", change(back, "income", [(hdfc, "80")], [(None, "80")], **paid((shop, "30"), (shop, "20")))),
        ("deleting an entry another is related to", {"do": "delete", "id": tea}),
        ("deleting the last entry with a tag", {"do": "delete", "id": card}),
        ("deleting one that crossed", {"do": "delete", "id": bill}),
        ("a new bank account with money in it", on_account("add_account", axis, entry="axis opens", account={"name": "Axis", "type": "assets.cash", "balance": "1500.5", "details": "Salary"})),
        ("spending from it", record("coffee", "expense", [(food, "50")], [(axis, "50")])),
        ("a new card with what is owed on it, sent days later", on_account("add_account", amex, "2026-09-08", "amex opens", account={"name": "Amex", "type": "liabilities.cards", "balance": "900", "statement_day": 5, "due_day": 25})),
        ("a new reserve with nothing in it", on_account("add_account", pf, entry="pf opens", account={"name": "PF", "type": "assets.investment"})),
        ("a loan by a name an account has", on_account("add_account", _id("dup"), entry="dup opens", account={"name": "amex", "type": "liabilities.loan"})),
        ("an account called Contacts", on_account("add_account", _id("dup"), entry="dup opens", account={"name": "Contacts", "type": "assets.cash"})),
        ("a loan with bill days", on_account("add_account", _id("dup"), entry="dup opens", account={"name": "Car", "type": "liabilities.loan", "statement_day": 5, "due_day": 25})),
        ("its name and note change", on_account("change_account", axis, entry="unused", change={"name": "Axis Bank", "details": ""})),
        ("to a name another has", on_account("change_account", axis, entry="unused", change={"name": "hdfc"})),
        ("only its capitals change", on_account("change_account", axis, entry="unused", change={"name": "AXIS bank"})),
        ("what is in it is put right: less", on_account("change_account", axis, entry="axis less", change={"balance": "1000"})),
        ("what is owed is put right: more, on an earlier day", on_account("change_account", amex, "2026-09-09", "amex more", change={"balance": "950.25"})),
        ("a balance that is right already", on_account("change_account", amex, "2026-09-09", "unused", change={"balance": "950.25"})),
        ("its bill days and rounding", on_account("change_account", amex, entry="unused", change={"statement_day": 10, "due_day": 30, "bill_rounding": "up"})),
        ("bill days on a bank account", on_account("change_account", axis, entry="unused", change={"statement_day": 10, "due_day": 30})),
        ("one bill day without the other", on_account("change_account", axis, entry="unused", change={"statement_day": 10})),
        ("closing one with money in it", on_account("close_account", axis)),
        ("deleting one with entries", on_account("delete_account", axis)),
        ("emptying it ahead of time", record("empty", "transfer", [(hdfc, "1000")], [(axis, "1000")], date="2026-09-12")),
        ("closing it before that day", on_account("close_account", axis)),
        ("closing one that is empty", on_account("close_account", pf)),
        ("closing it again", on_account("close_account", pf, "2026-09-09")),
        ("a balance on a closed one", on_account("change_account", pf, entry="unused", change={"balance": "5"})),
        ("spending from a closed one", record("late", "expense", [(food, "1")], [(pf, "1")])),
        ("reopening it", on_account("reopen_account", pf)),
        ("deleting one with nothing in it", on_account("delete_account", pf)),
        ("a new category", {"do": "add_category", "id": gym, "category": {"name": "Gym", "kind": "expense", "icon": "dumbbell"}}),
        ("one with a colour", {"do": "add_category", "id": books_, "category": {"name": "Books", "kind": "expense", "icon": "book-open", "tint": "blue"}}),
        ("an income one by an expense one's name", {"do": "add_category", "id": gifts, "category": {"name": "gym", "kind": "income", "icon": "gift"}}),
        ("spending on it", record("squat", "expense", [(gym, "40")], [(hdfc, "40")])),
        ("its name, icon and colour change", {"do": "change_category", "id": gym, "change": {"name": "Fitness", "icon": "gift", "tint": "rose"}}),
        ("back to its icon's colour", {"do": "change_category", "id": gym, "change": {}, "own_tint": True}),
        ("a name another category has", {"do": "change_category", "id": gym, "change": {"name": "FOOD"}}),
        ("removing one with entries closes it", remove(gym)),
        ("removing one without deletes it", remove(books_)),
        ("spending on a closed one", record("late", "expense", [(gym, "1")], [(hdfc, "1")])),
        ("bringing it back", {"do": "reopen_category", "id": gym}),
        ("a new envelope", on_envelope("add_envelope", pets, envelope={"name": "Pets", "details": "Food and vet"})),
        ("another", on_envelope("add_envelope", taxi, envelope={"name": "Taxi"})),
        ("by the name of finode's own", on_envelope("add_envelope", _id("dup"), envelope={"name": "credit dues"})),
        ("filling the new one", move("pets fill", "300", to=pets)),
        ("from one new one to the other", move("pets taxi", "50", to=taxi, source=pets)),
        ("an entry on both", record("vet", "expense", [(food, "90")], [(hdfc, "90")], **paid((pets, "60"), (taxi, "30")))),
        ("its name and note change too", on_envelope("change_envelope", pets, change={"name": "Dog", "details": ""})),
        ("to a name another envelope has", on_envelope("change_envelope", pets, change={"name": "home"})),
        ("into itself", on_envelope("merge_envelope", pets, into=pets)),
        ("into a closed one", on_envelope("merge_envelope", pets, into=spare)),
        ("one becomes part of the other", on_envelope("merge_envelope", taxi, into=pets)),
        ("removing one with money in it closes it", shut(pets, "pets shut")),
        ("removing a new one deletes it", on_envelope("add_envelope", taxi, envelope={"name": "Taxi"})),
        ("and it is gone", shut(taxi, "taxi shut")),
        ("a tag's new name", {"do": "rename_tag", "tag": "weekly-shop", "name": "Big Shop"}),
        ("the same name again", {"do": "rename_tag", "tag": "big-shop", "name": "big shop"}),
        ("a name no tag can have", {"do": "rename_tag", "tag": "big-shop", "name": "2 shops"}),
        ("two tags on one entry", record("both", "expense", [(food, "5")], [(hdfc, "5")], tags=["food", "big-shop"])),
        ("the name of another tag: the two become one", {"do": "rename_tag", "tag": "big-shop", "name": "food"}),
        ("deleting a tag", {"do": "delete_tag", "tag": "food"}),
    ]  # fmt: skip


def _fields(rows: list[dict], row_id: str, *names: str) -> dict | None:
    return next(({name: r[name] for name in names} for r in rows if r["id"] == row_id), None)


def _after(rows: dict[str, list[dict]], action: dict) -> dict:
    """What the entry or the move has become, in words that do not depend on ids the server picks."""

    def money(amount: str) -> str:
        return f"{Decimal(amount):.2f}"

    def move(found: dict) -> dict:
        legs = [[x["envelope_id"], money(x["amount"])] for x in rows["legs"] if x["move_id"] == found["id"]]
        return {"date": found["date"], "note": found["note"], "legs": sorted(legs)}

    do = action["do"]
    if do in ("rename_tag", "delete_tag"):
        tags = {t["id"]: t["name"] for t in rows["tags"]}
        on = sorted([tags[x["tag_id"]], x["transaction_id"]] for x in rows["transaction_tags"])
        return {"tags": sorted(tags.values()), "on": on}
    if do.endswith("_envelope"):
        days = {m["id"]: m["date"] for m in rows["moves"]}
        kept = action["into"] if do == "merge_envelope" else action["id"]
        return {
            "envelope": _fields(rows["envelopes"], action["id"], "name", "details", "closed_on"),
            "legs": sorted([days[x["move_id"]], money(x["amount"])] for x in rows["legs"] if x["envelope_id"] == kept),
            "moves": len(days),
            "closing": next((move(m) for m in rows["moves"] if m["id"] == action.get("move_id")), None),
        }
    if do.endswith(("_account", "_category")):
        fields = ("name", "details", "type", "parent_id", "closed_on", "statement_day", "due_day", "bill_rounding")
        named = None
        if "entry_id" in action:
            named = _after(rows, {"do": "record", "id": action["entry_id"]})["entry"]
        return {"account": _fields(rows["accounts"], action["id"], *fields, "icon", "tint"), "entry": named}
    if do == "move":
        return {"move": next((move(m) for m in rows["moves"] if m["id"] == action["id"]), None)}
    entry = next((t for t in rows["transactions"] if t["id"] == action["id"]), None)
    names = {t["id"]: t["name"] for t in rows["tags"]}
    related = sorted(t["id"] for t in rows["transactions"] if t["related_id"] == action["id"])
    out: dict = {"tags": sorted(names.values()), "related_to_it": related, "entry": None}
    if entry is not None:
        out["entry"] = {k: entry[k] for k in ("date", "payee", "comment", "related_id")} | {
            "lines": sorted(
                [p["account_id"], p["side"], money(p["amount"]), p["posted_on"]]
                for p in rows["postings"]
                if p["transaction_id"] == entry["id"]
            ),
            "tags": sorted(names[x["tag_id"]] for x in rows["transaction_tags"] if x["transaction_id"] == entry["id"]),
            "moves": [move(m) for m in rows["moves"] if m["transaction_id"] == entry["id"]],
        }
    return out


@pytest.fixture
def frozen(monkeypatch):
    """Before the person and their books exist, so their ids are those of household.json."""
    return freeze(monkeypatch, BOOKS["household"].written)


def test_what_a_phones_changes_do_is_what_the_examples_say(frozen, client, request):
    books = BOOKS["household"]
    for fixture in books.needs:
        request.getfixturevalue(fixture)
    books.write(client)
    feed = client.get("/api/sync").json()
    steps = []
    for about, action in _steps(feed["rows"]):
        sent = client.post(
            "/api/sync",
            json={
                "epoch": feed["epoch"],
                "key": _id(about),
                "action": {**action, "based_on": 10**9} if action["do"] in ON_AN_ENTRY else action,
            },
        ).json()
        assert sent["status"] in {"done", "refused"}, (about, sent)
        rows = client.get("/api/sync").json()["rows"]
        steps.append(
            {
                "about": about,
                "action": action,
                "refused": sent["reason"],
                "after": _after({"tags": [], "transaction_tags": [], **rows}, action),
            }
        )
    lines = ",\n".join("  " + json.dumps(s, ensure_ascii=False, separators=(",", ":"), sort_keys=True) for s in steps)
    text = f'{{\n "books": "household",\n "today": "{books.written}",\n "steps": [\n{lines}\n ]\n}}\n'
    if os.environ.get("FINODE_WRITE_EXAMPLES"):
        FILE.write_text(text)
    then, now = FILE.read_text().splitlines(), text.splitlines()
    changed = [(a, b) for a, b in zip(then, now, strict=False) if a != b]
    assert not changed and len(then) == len(now), (
        f"{len(changed)} lines differ (make worked-examples writes them again); the first: {changed[:1]}"
    )
