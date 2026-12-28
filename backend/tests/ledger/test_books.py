"""Books: everyone's ledger is kept in one, made with the roots, and every account, entry and line names it."""

import sqlalchemy as sa
from sqlmodel import select

from finode.models.account import Account
from finode.models.book import Book
from finode.models.transaction import Posting, Transaction
from finode.repositories import AccountRepository, BookRepository
from tests.books import category
from tests.conftest import TEST_USER_ID
from tests.data.test_backup import rich  # noqa: F401
from tests.guards.test_isolation import B_USER, signed_in_as


def test_a_new_contact_gets_one_book_with_their_roots(client, session):
    assert session.exec(select(Book)).all() == []
    client.get("/api/accounts/")
    client.get("/api/accounts/")
    [book] = session.exec(select(Book)).all()
    assert book.user_id == TEST_USER_ID and book.name == "My book"


def test_everything_recorded_is_in_the_contacts_own_book(client, session, rich, svc):
    with signed_in_as(B_USER):
        client.get("/api/accounts/")
        category(client, "Theirs")
    books = {b.user_id: b.id for b in session.exec(select(Book)).all()}
    assert set(books) == {TEST_USER_ID, B_USER}
    for model in (Account, Transaction, Posting):
        rows = session.exec(select(model)).all()
        assert rows
        assert all(r.book_id == books[r.user_id] for r in rows), model
    assert svc.reports.trial_balance().balanced


def test_an_edited_entry_keeps_its_new_lines_in_its_book(client, session, account, other_account, expense_account):
    line = {"side": "debit", "amount": "10"}
    made = client.post(
        "/api/transactions/",
        json={
            "date": "2026-12-01",
            "postings": [
                {**line, "account_id": other_account["id"]},
                {**line, "side": "credit", "account_id": account["id"]},
            ],
        },
    )
    assert made.status_code == 201, made.text
    changed = client.patch(
        f"/api/transactions/{made.json()['id']}",
        json={
            "postings": [
                {**line, "amount": "6", "account_id": other_account["id"]},
                {**line, "amount": "4", "account_id": expense_account["id"]},
                {**line, "side": "credit", "account_id": account["id"]},
            ]
        },
    )
    assert changed.status_code == 200, changed.text
    [book] = session.exec(select(Book)).all()
    lines = session.exec(select(Posting)).all()
    assert len(lines) == 3 and {p.book_id for p in lines} == {book.id}


def test_the_book_comes_along_with_the_account_list(client, session):
    client.get("/api/accounts/")
    session.info.pop("read_memory", None)
    AccountRepository(session, TEST_USER_ID).list()
    asked = []

    def note(*args):
        asked.append(args[2])

    sa.event.listen(session.get_bind(), "before_cursor_execute", note)
    try:
        assert BookRepository(session, TEST_USER_ID).current_id()
    finally:
        sa.event.remove(session.get_bind(), "before_cursor_execute", note)
    assert asked == [], "writing an entry pays no query to know its book"
