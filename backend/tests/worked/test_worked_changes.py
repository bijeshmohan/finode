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

    def paid(*parts) -> dict:
        return {"envelopes": [{"envelope_id": part, "amount": amount} for part, amount in parts]}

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
    ]  # fmt: skip


def _after(rows: dict[str, list[dict]], action: dict) -> dict:
    """What the entry or the move has become, in words that do not depend on ids the server picks."""

    def money(amount: str) -> str:
        return f"{Decimal(amount):.2f}"

    def move(found: dict) -> dict:
        legs = [[x["envelope_id"], money(x["amount"])] for x in rows["legs"] if x["move_id"] == found["id"]]
        return {"date": found["date"], "note": found["note"], "legs": sorted(legs)}

    if action["do"] == "move":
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
                "action": action if action["do"] in {"record", "move"} else {**action, "based_on": 10**9},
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
