"""The books table: the set of books a person's ledger is kept in. Accounts, transactions and postings all name theirs."""

from uuid import UUID, uuid4

from sqlalchemy import Index, UniqueConstraint
from sqlmodel import Field

from .utils import TimestampMixin

DEFAULT_BOOK_NAME = "My book"


class Book(TimestampMixin, table=True):
    """One set of books: its own five roots, accounts and entries. An entry never crosses from one book to another; the
    database holds that (the (…, book_id) foreign keys of accounts, transactions and postings).

    Everyone has exactly one for now (the owner's choice, 2026-12-22), made with the roots; `uq_books_user` keeps it to
    one, because reads are still filtered by the person, not by the book: a second book needs them filtered by book
    first (docs/developer/reference/ledger.md, "Books")."""

    __tablename__ = "books"
    __table_args__ = (
        Index("uq_books_user", "user_id", unique=True),
        # What accounts and transactions point at, so a book and what is in it always belong to the same person.
        UniqueConstraint("id", "user_id", name="uq_books_id_user"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="auth.users.id")
    name: str = Field(default=DEFAULT_BOOK_NAME, max_length=40)
