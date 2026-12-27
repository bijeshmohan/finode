"""What a phone sends about contacts (`POST /api/sync`): the contacts themselves, money between them and the person, bills and
income shared with them, all under the ids the phone gave and each in one commit with its receipt."""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlmodel import Session

from finode.clock import local_today
from tests.api.test_phone_changes import again, books, pulled, send, spend  # noqa: F401  (books is a fixture)
from tests.svc import services


def today() -> str:
    return str(local_today())


def contact(name: str, **details) -> dict:
    return {"do": "add_contact", "id": str(uuid4()), "contact": {"name": name, **details}}


def owes(who: str, amount: str = "100", direction: str = "receivable", **extra) -> dict:
    opening = {"direction": direction, "amount": amount, "date": today(), **extra}
    return {"do": "open_balance", "id": str(uuid4()), "contact_id": who, "opening": opening}


def settle(who: str, account: str, amount: str, direction: str = "received") -> dict:
    paid = {"direction": direction, "amount": amount, "date": today(), "account_id": account}
    return {"do": "settle", "id": str(uuid4()), "contact_id": who, "settlement": paid}


def lend(books, who: str, amount: str = "50", **extra) -> dict:
    rows = [
        {"choice": who, "side": "debit", "amount": amount},
        {"choice": books["hdfc"], "side": "credit", "amount": amount},
    ]
    return {"kind": "transfer", "date": today(), "rows": rows, **extra}


def shared(books, who: str, amount: str = "90") -> dict:
    share = {"kind": "expense", "method": "equal", "contacts": [{"contact_id": who}]}
    half = str(Decimal(amount) / 2)
    rows = [
        {"choice": books["food"], "side": "debit", "amount": half},
        {"choice": books["hdfc"], "side": "credit", "amount": amount},
    ]
    return spend(books) | {"rows": rows, "total": amount, "share": share}


def shared_income(books, who: str) -> dict:
    share = {"kind": "income", "account_id": books["hdfc"], "contacts": [{"contact_id": who, "theirs": "30"}]}
    return {"kind": "income", "date": today(), "payee": "Client", "total": "100", "share": share}


def owed(client, who: str) -> Decimal:
    """What they owe, less what is owed to them."""
    found = client.get(f"/api/contacts/{who}/summary").json()
    return Decimal(found["net_balance"])


def test_each_of_these_is_one_commit_with_its_receipt(client, session, books, monkeypatch):
    phone = pulled(client)
    asha, ravi, twin = contact("Asha", phone="98"), contact("Ravi"), contact("ASHA")
    who = asha["id"]
    opening, paid, loan, bill, income, gift = (
        owes(who),
        settle(who, books["hdfc"], "40"),
        *(str(uuid4()) for _ in "1234"),
    )
    forgiven = {"direction": "receivable", "amount": "10", "date": today(), "category_id": books["food"]}
    let_go = {"do": "forgive", "id": str(uuid4()), "contact_id": who, "forgive": forgiven}
    borrowed = lend(books, who, "500")
    for row in borrowed["rows"]:
        row["side"] = "credit" if row["side"] == "debit" else "debit"
    commits = []
    commit = Session.commit
    monkeypatch.setattr(Session, "commit", lambda self: (commits.append(1), commit(self))[1])
    for action, left in (
        (asha, 0),
        (ravi, 0),
        (twin, 0),
        ({"do": "change_contact", "id": who, "change": {"notes": "Flatmate"}}, 0),
        (opening, 100),
        ({"do": "change_opening", "id": opening["id"], "change": {"amount": "120"}}, 120),
        (paid, 80),
        (let_go, 70),
        ({"do": "delete", "id": let_go["id"]}, 80),
        ({"do": "delete", "id": paid["id"]}, 120),
        ({"do": "record", "id": loan, "form": lend(books, who)}, 170),
        ({"do": "change", "id": loan, "form": lend(books, who, "60")}, 180),
        ({"do": "change", "id": loan, "form": shared(books, who)}, 165),
        ({"do": "change", "id": loan, "form": spend(books)}, 120),
        ({"do": "delete", "id": loan}, 120),
        ({"do": "record", "id": bill, "form": shared(books, who)}, 165),
        ({"do": "change", "id": bill, "form": shared(books, who, "100")}, 170),
        ({"do": "categories", "id": bill, "parts": []}, 170),
        ({"do": "delete", "id": bill}, 120),
        ({"do": "record", "id": income, "form": shared_income(books, who)}, 90),
        ({"do": "delete", "id": income}, 120),
        ({"do": "record", "id": gift, "form": spend(books, payee=None, payee_contact=who)}, 120),
        ({"do": "change", "id": gift, "form": spend(books, "7", payee=None, payee_contact=who)}, 120),
        # Borrowing more than they owe evens out: the two are one entry's doing, in the same commit.
        ({"do": "record", "id": bill, "form": borrowed}, -380),
        ({"do": "delete", "id": bill}, 120),
        (settle(who, books["cash"], "120"), 0),
        *[({"do": "archive_contact", "id": who}, 0)] * 2,
        *[({"do": "restore_contact", "id": who}, 0)] * 2,
        ({"do": "remove_contact", "id": who}, 0),
        ({"do": "remove_contact", "id": ravi["id"]}, 0),
    ):
        commits.clear()
        key = str(uuid4())
        sent = send(client, phone, {"based_on": 10**9, **action}, key)
        assert sent["status"] == "done", (action, sent)
        assert len(commits) == 1, action
        assert send(client, phone, {"based_on": 10**9, **action}, key) == again(sent), "made twice"
        assert owed(client, who) == left, action
        assert services(session).reports.trial_balance().balanced
    phone.pull()
    assert phone.tables == pulled(client).tables
    kept = {UUID(x).hex for x in (opening["id"], gift)}
    assert kept <= set(phone.tables["transactions"]), "an entry keeps the id the phone gave it"
    assert phone.tables["contacts"][UUID(who).hex]["archived_at"], "someone with history is archived"
    assert UUID(ravi["id"]).hex not in phone.tables["contacts"]


def test_the_same_contact_added_on_two_phones_is_one(client, books):
    first, second = pulled(client), pulled(client)
    mine, theirs = contact("Asha"), contact("asha")
    assert send(client, first, mine)["status"] == "done"
    assert send(client, second, theirs)["status"] == "done"
    here = theirs["id"]
    for action in (
        owes(here),
        settle(here, books["hdfc"], "10"),
        {"do": "forgive", "id": str(uuid4()), "contact_id": here, "forgive": owes(here, "5")["opening"]},
        *(
            {"do": "record", "id": str(uuid4()), "form": form}
            for form in (
                lend(books, here),
                shared(books, here),
                shared_income(books, here),
                spend(books, payee=None, payee_contact=here),
            )
        ),
    ):
        sent = send(client, second, action)
        assert sent["status"] == "done", (action, sent)
    assert owed(client, mine["id"]) == 100 - 10 - 5 + 50 + 45 - 30
    second.pull()
    assert list(second.tables["contacts"]) == [UUID(mine["id"]).hex]


@pytest.mark.parametrize("gone", [True, False])
def test_someone_removed_or_archived_elsewhere(client, books, gone):
    phone = pulled(client)
    asha = contact("Asha")
    send(client, phone, asha)
    who = asha["id"]
    if gone:
        assert client.delete(f"/api/contacts/{who}").status_code in {200, 204}
    else:
        assert client.post(f"/api/contacts/{who}/archive").status_code in {200, 204}
    before = pulled(client).tables
    assert send(client, phone, owes(who))["status"] == "refused"
    assert send(client, phone, {"do": "record", "id": str(uuid4()), "form": lend(books, who)})["status"] == "refused"
    renamed = send(client, phone, {"do": "change_contact", "id": who, "change": {"name": "Asha K"}})
    if gone:
        assert renamed["status"] == "gone"
        assert send(client, phone, {"do": "remove_contact", "id": who})["status"] == "done"
        assert pulled(client).tables == before


def test_what_is_paid_back_stands_in_the_way(client, books):
    phone = pulled(client)
    asha = contact("Asha")
    who, loan = asha["id"], str(uuid4())
    for action in (asha, {"do": "record", "id": loan, "form": lend(books, who)}, settle(who, books["hdfc"], "20")):
        assert send(client, phone, action)["status"] == "done"
    phone.pull()
    for action in (
        {"do": "delete", "id": loan},
        {"do": "change", "id": loan, "form": spend(books)},
        settle(who, books["hdfc"], "31"),
        {"do": "record", "id": str(uuid4()), "form": lend(books, who) | {"date": None}},
        {"do": "record", "id": str(uuid4()), "form": lend(books, who, tags=["trip"])},
    ):
        sent = send(client, phone, {"based_on": phone.revision, **action})
        assert sent["status"] == "refused" and sent["reason"], (action, sent)
    before = phone.tables
    assert before == pulled(client).tables


def test_opening_balances_made_with_a_contact(client):
    """The first balance in the books is what someone owes: the account it needs has the phone's id for it."""
    phone = pulled(client)
    asha, called = contact("Asha"), str(uuid4())
    first = owes(asha["id"]) | {"opening_id": called}
    second = owes(asha["id"], "5") | {"opening_id": str(uuid4())}
    for action in (asha, first, second):
        assert send(client, phone, action)["status"] == "done"
    phone.pull()
    assert [a["id"] for a in phone.tables["accounts"].values() if a["name"] == "Opening Balances"] == [called]


def test_settings_are_changed_from_a_phone(client, books):
    phone = pulled(client)
    order = ["liabilities.loan", "assets.cash", "liabilities.cards", "assets.investment"]
    named = {"first_name": " Asha ", "last_name": "Rao", "account_type_order": order}
    first = send(client, phone, {"do": "settings", "change": named}, "the-same-key")
    assert first["status"] == "done"
    assert send(client, phone, {"do": "settings", "change": named}, "the-same-key") == again(first)
    assert send(client, phone, {"do": "settings", "change": {"last_name": ""}})["status"] == "done"
    kept = client.get("/api/profile/").json()
    assert (kept["first_name"], kept["last_name"], kept["account_type_order"]) == ("Asha", None, order)
    unknown = send(client, phone, {"do": "settings", "change": {"default_currency": "XYZ"}})
    assert (unknown["status"], unknown["reason"]) == ("refused", "unknown currency 'XYZ'!")


def test_an_app_from_before_the_rename_is_still_understood(client, books):
    """Until 2026-12-27 a contact was called a person: what such an app has waiting is made all the same."""
    phone = pulled(client)
    asha = str(uuid4())
    opening = {"direction": "receivable", "amount": "100", "date": today()}
    paid = {"direction": "received", "amount": "40", "date": today(), "account_id": books["hdfc"]}
    forgiven = {"direction": "receivable", "amount": "10", "date": today(), "category_id": books["food"]}
    bill = shared(books, asha)
    bill["share"]["people"] = bill["share"].pop("contacts")
    income = shared_income(books, asha)
    income["share"]["people"] = income["share"].pop("contacts")
    for action in (
        {"do": "add_person", "id": asha, "person": {"name": "Asha"}},
        {"do": "change_person", "id": asha, "change": {"phone": "98"}},
        {"do": "open_balance", "id": str(uuid4()), "person_id": asha, "opening": opening},
        {"do": "settle", "id": str(uuid4()), "person_id": asha, "settlement": paid},
        {"do": "forgive", "id": str(uuid4()), "person_id": asha, "forgive": forgiven},
        {"do": "record", "id": str(uuid4()), "form": bill},
        {"do": "record", "id": str(uuid4()), "form": income},
    ):
        assert send(client, phone, action)["status"] == "done", action["do"]
    assert owed(client, asha) == Decimal("65"), (
        "100 less 40 paid and 10 forgiven, 45 of the bill, less 30 held for them"
    )
    other = str(uuid4())
    for do, archived in (("add", False), ("archive", True), ("restore", False)):
        action = {"do": f"{do}_person", "id": other} | ({"person": {"name": "Ravi"}} if do == "add" else {})
        assert send(client, phone, action)["status"] == "done"
        assert client.get(f"/api/contacts/{other}").json()["archived"] is archived
    assert send(client, phone, {"do": "remove_person", "id": other})["status"] == "done"
    assert client.get(f"/api/contacts/{other}").status_code == 404


@pytest.mark.parametrize("do", [None, 7, ["add_person"], "marry_person"])
def test_an_action_nobody_knows_is_refused(client, books, do):
    body = {"epoch": "x", "key": "k" * 12, "action": {"do": do, "id": str(uuid4())}}
    assert client.post("/api/sync", json=body).status_code == 422
