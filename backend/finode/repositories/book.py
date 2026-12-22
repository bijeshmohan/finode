"""Persistence for the person's book (one each for now) and the envelopes finode makes with it, always filtered by the user's id."""

from uuid import UUID

from sqlmodel import Session, select

from ..models.book import Book
from ..models.envelope import SYSTEM_ENVELOPES, Envelope
from .cache import remembered


class BookRepository:
    def __init__(self, db: Session, uid: UUID):
        self.db = db
        self.uid = uid

    def read(self) -> Book | None:
        return self.db.exec(select(Book).where(Book.user_id == self.uid)).first()

    def current_id(self) -> UUID:
        """The id of the book what is written now goes in. The account list brings it along (AccountRepository.list),
        so asking after a read of the accounts costs no query. Made on first use; nothing is committed, and the caller
        that commits handles losing a race to make it (`uq_books_user`), as AccountService._ensure_roots does."""

        def load() -> UUID:
            found = self.db.exec(select(Book.id).where(Book.user_id == self.uid)).first()
            return found if found is not None else self._create().id

        return remembered(self.db, ("book", self.uid), load)

    def _create(self) -> Book:
        book = Book(user_id=self.uid)
        self.db.add(book)
        self.db.flush()
        for key, name, icon, details in SYSTEM_ENVELOPES:  # the budget's own three, from the start
            self.db.add(
                Envelope(user_id=self.uid, book_id=book.id, name=name, icon=icon, details=details, system_key=key)
            )
        self.db.flush()
        return book
