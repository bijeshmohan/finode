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


def test_every_book_has_finodes_three_envelopes_and_only_unallocated_is_ever_seen(client, session, books):
    book = session.exec(select(Book)).one()
    own = session.exec(select(Envelope).where(Envelope.system_key != None)).all()  # noqa: E711 (SQL's IS NOT NULL)
    assert {(e.name, e.system_key, e.book_id) for e in own} == {
        ("Inflow", "inflow", book.id),
        ("Unallocated", "unallocated", book.id),
        ("Outflow", "outflow", book.id),
    }
    assert {e["name"] for e in envelopes(client)["envelopes"]} == {"Food", "Home"}
    assert client.get("/api/backup").json()["envelopes"] and len(client.get("/api/backup").json()["envelopes"]) == 2
    for e in own:  # never read, renamed, closed, deleted, filled or spent from by the person
        assert client.get(f"/api/envelopes/{e.id}").status_code == 404
        assert client.patch(f"/api/envelopes/{e.id}", json={"name": "Mine"}).status_code == 404
        assert client.post(f"/api/envelopes/{e.id}/close").status_code == 404
        assert client.delete(f"/api/envelopes/{e.id}").status_code == 404
        move = {"to_envelope_id": str(e.id), "amount": "1"}
        assert client.post("/api/envelopes/moves", json=move).status_code == 404
    taken = client.post("/api/envelopes/", json={"name": "unallocated", "icon": "tag"})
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
        "Outflow": "120.00",
    }
    sip = record(client, b["fund"], b["bank"], "200", (b["home"], "200"))
    assert legs_of(session, sip["id"]) == {"Home": "-200.00", "Outflow": "200.00"}
    refund = record(client, b["bank"], b["expenses"], "20", (b["food"], "15"))
    assert legs_of(session, refund["id"]) == {"Inflow": "-20.00", "Food": "15.00", "Unallocated": "5.00"}
    assert legs_of(session, record(client, b["card"], b["bank"], "120")["id"]) == {}, "paying the card stays inside"
    assert legs_of(session, record(client, b["fund"], b["income"], "5")["id"]) == {}, "a fund's interest is outside"
    view = envelopes(client)
    assert (view["unallocated"], view["in_envelopes"], view["cash"]) == ("585.00", "115.00", "700.00")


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
    assert not session.exec(select(Move)).all()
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
    from finode.services.erase import EraseService
    from tests.conftest import TEST_USER_ID

    EraseService(session, TEST_USER_ID).erase_books()
    assert not session.exec(select(Envelope)).all() and not session.exec(select(Leg)).all()
    client.get("/api/accounts/")
    assert {e.name for e in session.exec(select(Envelope)).all()} == {"Inflow", "Unallocated", "Outflow"}
