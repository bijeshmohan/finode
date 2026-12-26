"""The budget is a ledger in the same book as the accounts (2026-12-22): envelopes, moves and legs. finode's own
envelopes, what each kind of entry writes, and that a move is saved, changed and deleted with its entry.
(tests/conftest.py checks after every test that the two ledgers agree.)"""

from datetime import timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from finode.clock import local_today
from finode.models import Book, Envelope, Leg, Move, Posting
from tests.books import leg, new_envelope, split
from tests.budget.test_budget import account
from tests.svc import envelopes, services


@pytest.fixture
def books(client, root_accounts):
    made = {
        "bank": account(client, root_accounts, "Bank", "Assets"),
        "card": account(client, root_accounts, "Card", "Liabilities"),
        "fund": client.post("/api/accounts/", json={"name": "Fund", "type": "assets.investment"}).json(),
        "food": new_envelope(client, "Food"),
        "home": new_envelope(client, "Home"),
        "expenses": {"id": root_accounts["Expenses"]},
        "income": {"id": root_accounts["Income"]},
    }
    return made


def record(client, target, source, amount, *parts, **extra) -> dict:
    body = {"postings": [leg(target, "debit", amount), leg(source, "credit", amount)], **extra}
    if parts:
        body["envelopes"] = split(*parts)
    response = client.post("/api/transactions/", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def legs_of(session, transaction_id: str | None) -> dict[str, str]:
    """What an entry's move (or, for none, every move of the person's own) did to each envelope, by name."""
    session.expire_all()
    rows = session.exec(
        select(Envelope.name, Leg.amount)
        .join(Leg, Leg.envelope_id == Envelope.id)
        .join(Move, Move.id == Leg.move_id)
        .where(Move.transaction_id == (UUID(transaction_id) if transaction_id else None))
    ).all()
    found: dict[str, Decimal] = {}
    for name, amount in rows:
        found[name] = found.get(name, Decimal(0)) + amount
    return {name: str(amount) for name, amount in found.items()}


def test_every_book_has_finodes_own_envelopes_and_nobody_changes_them(client, session, books):
    book = session.exec(select(Book)).one()
    own = session.exec(select(Envelope).where(Envelope.system_key != None)).all()  # noqa: E711 (SQL's IS NOT NULL)
    assert {(e.name, e.system_key, e.book_id) for e in own} == {
        ("Inflow", "inflow", book.id),
        ("Unallocated", "unallocated", book.id),
        ("Outflow", "outflow", book.id),
        ("Credit Dues", "credit", book.id),
    }
    assert {e["name"] for e in envelopes(client)["envelopes"]} == {"Food", "Home"}
    assert client.get("/api/backup").json()["envelopes"] and len(client.get("/api/backup").json()["envelopes"]) == 2
    for e in own:  # never read, renamed, closed, deleted or merged; only Credit Dues takes money in and out
        assert client.get(f"/api/envelopes/{e.id}").status_code == 404
        assert client.patch(f"/api/envelopes/{e.id}", json={"name": "Mine"}).status_code == 404
        assert client.post(f"/api/envelopes/{e.id}/close").status_code == 404
        assert client.post(f"/api/envelopes/{e.id}/reopen").status_code == 404
        assert client.delete(f"/api/envelopes/{e.id}").status_code == 404
        movable = e.system_key == "credit"
        move = {"to_envelope_id": str(e.id), "amount": "1"}
        assert client.post("/api/envelopes/moves", json=move).status_code == (201 if movable else 404)
        filled = client.post("/api/envelopes/fill", json={"fills": {str(e.id): "1"}})
        assert filled.status_code == (201 if movable else 404), filled.text
        assert client.post(f"/api/envelopes/{books['food']['id']}/merge", json={"into": str(e.id)}).status_code == 404
        assert client.post(f"/api/envelopes/{e.id}/merge", json={"into": books["food"]["id"]}).status_code == 404
        seen = client.get(f"/api/views/envelope/{e.id}")
        assert seen.status_code == (200 if e.system_key == "credit" else 404), "only Credit Dues has a page"
    for name in ("unallocated", "credit dues"):
        taken = client.post("/api/envelopes/", json={"name": name})
        assert taken.status_code == 400 and "finode's own" in taken.text


def test_what_each_kind_of_entry_writes(client, session, books):
    b = books
    salary = record(client, b["bank"], b["income"], "1000")
    assert legs_of(session, salary["id"]) == {"Inflow": "-1000.00", "Unallocated": "1000.00"}
    client.post("/api/envelopes/fill", json={"fills": {b["food"]["id"]: "300", b["home"]["id"]: "100"}})
    assert legs_of(session, None) == {"Unallocated": "-400.00", "Food": "300.00", "Home": "100.00"}
    shop = record(client, b["expenses"], b["card"], "120", (b["food"], "70"), (b["home"], "30"))
    assert legs_of(session, shop["id"]) == {
        "Food": "-70.00",
        "Home": "-30.00",
        "Unallocated": "-20.00",
        "Credit Dues": "120.00",
    }, "the money is still in the bank, kept for the bill"
    sip = record(client, b["fund"], b["bank"], "200", (b["home"], "200"))
    assert legs_of(session, sip["id"]) == {"Home": "-200.00", "Outflow": "200.00"}
    refund = record(client, b["bank"], b["expenses"], "20", (b["food"], "15"))
    assert legs_of(session, refund["id"]) == {"Inflow": "-20.00", "Food": "15.00", "Unallocated": "5.00"}
    bill = record(client, b["card"], b["bank"], "120")
    assert legs_of(session, bill["id"]) == {"Credit Dues": "-120.00", "Outflow": "120.00"}, "no other envelope moves"
    assert legs_of(session, record(client, b["fund"], b["income"], "5")["id"]) == {}, "a fund's interest is outside"
    view = envelopes(client)
    assert (view["unallocated"], view["in_envelopes"], view["cash"]) == ("585.00", "115.00", "700.00")


def credit(client) -> dict:
    """Credit Dues as the Envelopes page shows it."""
    return client.get("/api/views/envelopes").json()["credit"]


def in_cash(client) -> Decimal:
    """What the envelopes a person sees hold together: Unallocated, their own and Credit Dues (whose spare above what
    is owed, or shortfall below it, is in `in_envelopes`)."""
    view = client.get("/api/views/envelopes").json()
    return sum((Decimal(view[k]) for k in ("unallocated", "in_envelopes")), Decimal(view["credit"]["owed"]))


def test_credit_dues_holds_what_is_owed_and_the_envelopes_add_up_to_the_cash_accounts(client, books):
    b = books
    record(client, b["bank"], b["income"], "1000")
    client.post("/api/envelopes/fill", json={"fills": {b["food"]["id"]: "300"}})
    assert credit(client)["balance"] == "0.00" and in_cash(client) == 1000
    record(client, b["expenses"], b["card"], "200", (b["food"], "200"), payee="Market")
    assert credit(client)["balance"] == "200.00", "nobody had to put it there"
    assert envelopes(client)["unallocated"] == "700.00"
    assert in_cash(client) == 1000, "nothing has left the bank yet"
    record(client, b["expenses"], b["card"], "50")
    assert (credit(client)["balance"], envelopes(client)["unallocated"]) == ("250.00", "650.00"), "in no envelope yet"
    assert envelopes(client)["to_file_total"] == "50.00", "and it still waits to be filed"
    record(client, b["card"], b["expenses"], "30", (b["food"], "30"))
    assert credit(client)["balance"] == "220.00", "a refund on the card is less to pay"
    before = envelopes(client)
    record(client, b["card"], b["bank"], "220", payee="Card bill")
    after = envelopes(client)
    assert credit(client)["balance"] == "0.00" and in_cash(client) == 780
    assert (after["unallocated"], after["in_envelopes"]) == (before["unallocated"], before["in_envelopes"])
    assert after["to_file"] == before["to_file"], "a bill has nothing to file"
    record(client, b["card"], b["bank"], "10")
    assert (credit(client)["balance"], credit(client)["short"]) == ("-10.00", False), "paid more than was owed"


def test_credit_dues_has_a_page_to_look_at(client, books):
    b = books
    record(client, b["expenses"], b["card"], "200", (b["food"], "200"), payee="Market")
    record(client, b["card"], b["bank"], "150", comment="November bill")
    page = client.get(f"/api/views/envelope/{credit(client)['envelope_id']}").json()
    assert page["system"] and page["envelope"]["name"] == "Credit Dues"
    assert {o["name"] for o in page["others"]} == {"Food", "Home"}, "for the Move sheet"
    assert (page["month"]["filled"], page["month"]["spent"]) == ("200.00", "150.00")
    assert sorted((ln["kind"], ln["amount"], ln["payee"], ln["note"]) for ln in page["lines"]) == [
        ("repaid", "-150.00", None, "November bill"),
        ("reserved", "200.00", "Market", None),
    ]
    assert page["lines"][0]["balance"] == "50.00"
    assert not client.get(f"/api/views/envelope/{b['food']['id']}").json()["system"]


def test_money_moved_out_of_credit_dues_leaves_it_short_until_covered(client, books):
    b = books
    record(client, b["bank"], b["income"], "1000")
    record(client, b["expenses"], b["card"], "300")
    assert (credit(client)["balance"], credit(client)["owed"], credit(client)["short"]) == ("300.00", "300.00", False)
    out = {"from_envelope_id": credit(client)["envelope_id"], "to_envelope_id": b["food"]["id"], "amount": "100"}
    refused = client.post("/api/envelopes/moves", json=out)
    assert refused.status_code == 400 and "'Credit Dues' holds only 0" in refused.text, "nothing spare above the debt"
    assert client.post("/api/envelopes/moves", json={**out, "allow_short": True}).status_code == 201
    dues = credit(client)
    assert (dues["balance"], dues["owed"], dues["short"], dues["to_cover"]) == ("200.00", "300.00", True, "100.00")
    view = client.get("/api/views/envelopes").json()
    assert view["short_total"] == "100.00", "counted with the other short envelopes"
    assert "Credit Dues" not in {r["name"] for r in view["short"] + view["rows"]}, "never offered in a split"
    assert (view["unallocated"], view["in_envelopes"], view["cash"]) == ("700.00", "0.00", "700.00")
    assert in_cash(client) == 1000, "the money in the bank has not moved"
    cover = {"to_envelope_id": dues["envelope_id"], "amount": "60"}
    assert client.post("/api/envelopes/moves", json=cover).status_code == 201
    assert (credit(client)["to_cover"], credit(client)["short"]) == ("40.00", True)
    assert client.post("/api/envelopes/fill", json={"fills": {dues["envelope_id"]: "90"}}).status_code == 201
    dues = credit(client)
    assert (dues["balance"], dues["short"], dues["to_cover"]) == ("350.00", False, "0.00"), "50 more than is owed"
    assert envelopes(client)["short_total"] == "0.00"
    back = {"from_envelope_id": dues["envelope_id"], "amount": "51"}
    assert client.post("/api/envelopes/moves", json=back).status_code == 400, "only the 50 above the debt is spare"
    assert client.post("/api/envelopes/moves", json={**back, "amount": "50"}).status_code == 201
    assert credit(client)["balance"] == "300.00"


def test_credit_dues_moves_show_on_both_pages(client, books):
    b = books
    record(client, b["expenses"], b["card"], "300")
    dues = credit(client)["envelope_id"]
    move = {"from_envelope_id": dues, "to_envelope_id": b["food"]["id"], "amount": "100", "allow_short": True}
    assert client.post("/api/envelopes/moves", json=move).status_code == 201
    assert client.post("/api/envelopes/moves", json={"to_envelope_id": dues, "amount": "40"}).status_code == 201
    page = client.get(f"/api/views/envelope/{dues}").json()
    assert [(ln["kind"], ln["amount"], ln["other_name"]) for ln in page["lines"]] == [
        ("fill", "40.00", None),
        ("move_out", "-100.00", "Food"),
        ("reserved", "300.00", None),
    ]
    assert all(ln["move_id"] for ln in page["lines"][:2]) and page["lines"][0]["balance"] == "240.00"
    assert (page["envelope"]["short"], page["envelope"]["to_cover"]) == (True, "60.00")
    food = client.get(f"/api/views/envelope/{b['food']['id']}").json()
    assert [(ln["kind"], ln["other_name"]) for ln in food["lines"]] == [("move_in", "Credit Dues")]
    assert food["credit"]["name"] == "Credit Dues", "money can be moved into it from an envelope"
    assert "Credit Dues" not in {o["name"] for o in food["others"]}, "but nothing is merged into it"
    assert page["credit"] is None


def test_what_a_card_owed_when_it_was_added_is_kept_too(client):
    client.post("/api/accounts/", json={"name": "HDFC", "type": "assets.cash", "balance": "1000"})
    assert credit(client) is None, "nothing to show without a Credit account"
    made = client.post("/api/accounts/", json={"name": "Amex", "type": "liabilities.cards", "balance": "400"})
    assert made.status_code == 201, made.text
    assert credit(client)["balance"] == "400.00" and envelopes(client)["unallocated"] == "600.00"


def test_a_move_follows_its_entry(client, session, books):
    b = books
    made = record(client, b["expenses"], b["bank"], "100", (b["food"], "60"))
    url = f"/api/transactions/{made['id']}"
    ahead = local_today() + timedelta(days=9)
    assert client.patch(url, json={"date": ahead.isoformat()}).status_code == 200
    assert session.exec(select(Move.date)).one() == ahead
    assert envelopes(client)["unallocated"] == "0.00", "it has not happened yet"
    assert envelopes(client, ahead)["unallocated"] == "-40.00"
    more = {"postings": [leg(b["expenses"], "debit", "150"), leg(b["bank"], "credit", "150")]}
    assert client.patch(url, json=more).status_code == 200
    assert legs_of(session, made["id"]) == {"Food": "-60.00", "Unallocated": "-90.00", "Outflow": "150.00"}
    before = session.exec(select(Leg.id)).all()
    assert client.patch(url, json={"payee": "Shop"}).status_code == 200
    assert session.exec(select(Leg.id)).all() == before, "a new payee is nothing to the budget"
    inside = {"postings": [leg(b["card"], "debit", "150"), leg(b["bank"], "credit", "150")]}
    assert client.patch(url, json=inside).status_code == 200
    assert legs_of(session, made["id"]) == {"Credit Dues": "-150.00", "Outflow": "150.00"}, "now it pays the card"
    cash = client.post("/api/accounts/", json={"name": "Purse", "type": "assets.cash"}).json()
    inside = {"postings": [leg(cash, "debit", "150"), leg(b["bank"], "credit", "150")]}
    assert client.patch(url, json=inside).status_code == 200
    assert not session.exec(select(Move)).all(), "from one Cash account to another"
    assert client.patch(url, json=more).status_code == 200
    assert client.delete(url).status_code in (200, 204)
    assert not session.exec(select(Move)).all() and not session.exec(select(Leg)).all()


def test_the_check_names_an_entry_its_move_does_not_follow(client, session, books):
    made = record(client, books["expenses"], books["bank"], "100")
    assert services(session).envelopes.out_of_step() == []
    lines = session.exec(select(Posting)).all()
    for line in lines:  # as if something wrote the books without the budget
        line.amount = Decimal(90)
        session.add(line)
    session.commit()
    assert services(session).envelopes.out_of_step() == [UUID(made["id"])]
    services(session).transactions.tr.repost_all()
    session.commit()
    assert services(session).envelopes.out_of_step() == []
    assert legs_of(session, made["id"]) == {"Unallocated": "-90.00", "Outflow": "90.00"}


def test_the_database_keeps_one_move_for_an_entry_and_one_leg_for_an_envelope(client, session, books):
    made = record(client, books["expenses"], books["bank"], "100")
    move = session.exec(select(Move)).one()
    again = Move(user_id=move.user_id, book_id=move.book_id, date=move.date, transaction_id=UUID(made["id"]))
    session.add(again)
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()
    outflow = session.exec(select(Leg).where(Leg.amount > 0)).one()
    session.add(
        Leg(
            user_id=outflow.user_id,
            book_id=outflow.book_id,
            move_id=outflow.move_id,
            envelope_id=outflow.envelope_id,
            amount=Decimal(1),
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_erasing_the_books_takes_the_budget_and_the_next_book_starts_with_its_own(client, session, books):
    record(client, books["expenses"], books["bank"], "100", (books["food"], "60"))
    services(session)
    from finode.services.data.erase import EraseService
    from tests.conftest import TEST_USER_ID

    EraseService(session, TEST_USER_ID).erase_books()
    assert not session.exec(select(Envelope)).all() and not session.exec(select(Leg)).all()
    client.get("/api/accounts/")
    assert {e.name for e in session.exec(select(Envelope)).all()} == {
        "Inflow",
        "Unallocated",
        "Outflow",
        "Credit Dues",
    }
