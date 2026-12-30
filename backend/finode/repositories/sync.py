"""Reads the change feed: what changed in a person's synced rows after a revision. Keeps the receipts of what phones sent."""

from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Row, Table, and_, case, delete, event, or_, select, tuple_, update
from sqlmodel import Session, SQLModel, col, func

from ..models.contact import Dealing
from ..models.envelope import Leg, Move
from ..models.profile import Profile
from ..models.sync import Receipt, SyncChange, SyncState
from ..models.sync_triggers import SYNCED
from ..models.transaction import Posting, PostingSide, Transaction

# What a phone has no use for: whose row it is (its own), the book (there is one) and when the row was last written.
LEFT_OUT = {"user_id", "book_id", "updated"}
# Keys asked for in one query: SQLite and Postgres both limit how many values a statement may carry.
CHUNK = 500


def _plain(value: Any) -> Any:
    """A moment as text that sorts as it reads, in UTC and to the microsecond: a phone orders a day's entries by it, and
    the databases hand moments back differently (SQLite without a zone)."""
    if not isinstance(value, datetime):
        return value
    moment = value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class SyncRepository:
    def __init__(self, db: Session, uid: UUID):
        self.db = db
        self.uid = uid

    def freeze(self) -> None:
        """Read everything after this as it stands at one moment, whatever is saved meanwhile. Ends the transaction the
        session is in, so nothing may be waiting to be written."""
        self.db.rollback()
        if self.db.get_bind().dialect.name == "postgresql":
            self.db.connection(execution_options={"isolation_level": "REPEATABLE READ"})

    def state(self) -> tuple[str, int] | None:
        """The epoch and the latest revision. A deleted row keeps its change, so the latest never goes down."""
        epoch = self.db.exec(select(col(SyncState.epoch)).where(col(SyncState.user_id) == self.uid)).first()
        latest = self.db.exec(select(func.max(SyncChange.revision)).where(col(SyncChange.user_id) == self.uid)).one()
        return (epoch[0], latest[0] or 0) if epoch else None

    def changes(self, after: int, limit: int) -> tuple[Sequence[Row[Any]], bool]:
        """The changes after a revision, oldest first, and whether there are more. About `limit` of them: a revision is
        never cut in two, because the next page starts after a whole one."""
        c = col(SyncChange.revision)
        mine = select(SyncChange.table_name, SyncChange.row_key, SyncChange.revision, SyncChange.deleted).where(  # pyrefly: ignore[no-matching-overload]  # SQLModel columns
            col(SyncChange.user_id) == self.uid
        )
        last = self.db.exec(
            select(c).where(col(SyncChange.user_id) == self.uid, c > after).order_by(c).offset(limit - 1).limit(1)
        ).first()
        if last is None:
            return self.db.exec(mine.where(c > after).order_by(c)).all(), False
        rows = self.db.exec(mine.where(c > after, c <= last[0]).order_by(c)).all()
        more = self.db.exec(select(c).where(col(SyncChange.user_id) == self.uid, c > last[0]).limit(1)).first()
        return rows, more is not None

    def rows(self, table_name: str, keys: list[str]) -> dict[str, dict[str, Any]]:
        """The rows of a synced table with these keys, as the phone keeps them, by key."""
        table: Table = SQLModel.metadata.tables[table_name]
        key = [table.c[part] for part in SYNCED[table_name]]
        kept = [c for c in table.columns if c.name not in LEFT_OUT]
        found: dict[str, dict[str, Any]] = {}
        for start in range(0, len(keys), CHUNK):
            wanted = [tuple(UUID(part) for part in k.split(":")) for k in keys[start : start + CHUNK]]
            match = key[0].in_([w[0] for w in wanted]) if len(key) == 1 else tuple_(*key).in_(wanted)
            for row in self.db.execute(select(*key, *kept).where(and_(table.c.user_id == self.uid, match))).all():
                ids, values = row[: len(key)], row[len(key) :]
                found[":".join(i.hex for i in ids)] = dict(
                    zip((c.name for c in kept), map(_plain, values), strict=True)
                )
        return found

    def account_totals(self) -> dict[UUID, Decimal]:
        """Every account's debits less its credits, whatever the date: what a phone's own lines must come to."""
        signed = case((col(Posting.side) == PostingSide.DEBIT, col(Posting.amount)), else_=-col(Posting.amount))
        return self._totals(col(Posting.account_id), signed, col(Posting.user_id))

    def envelope_totals(self) -> dict[UUID, Decimal]:
        return self._totals(col(Leg.envelope_id), col(Leg.amount), col(Leg.user_id))

    def _totals(self, group: Any, value: Any, owner: Any) -> dict[UUID, Decimal]:
        return dict(self.db.execute(select(group, func.sum(value)).where(owner == self.uid).group_by(group)).all())

    # ---- what a phone sends ------------------------------------------------------------------------

    def take_turn(self) -> str | None:
        """Wait for any other writer to these books and keep them out until this transaction ends, as the triggers do at
        the first write. Taken before anything is read, so what a change is checked against is what it changes, and two
        phones sending at once cannot deadlock. Answers the epoch."""
        self.db.rollback()
        return self.db.execute(
            select(col(SyncState.epoch)).where(col(SyncState.user_id) == self.uid).with_for_update()
        ).scalar_one_or_none()

    def head(self) -> int:
        return (
            self.db.execute(
                select(func.max(SyncChange.revision)).where(col(SyncChange.user_id) == self.uid)
            ).scalar_one()
            or 0
        )

    def receipt(self, key: str) -> Receipt | None:
        return self.db.get(Receipt, (self.uid, key))

    @contextmanager
    def receipted(self, key: str, sign_off: Callable[[], None]) -> Generator[None]:
        """Whatever is committed inside is committed with its receipt, or neither is. The services commit for
        themselves, so the receipt goes in at that moment, when everything they wrote has its revision;
        `sign_off` runs just before it."""

        def sign(db: Session) -> None:
            db.flush()
            sign_off()
            db.add(Receipt(user_id=self.uid, key=key, revision=self.head()))

        event.listen(self.db, "before_commit", sign, once=True)
        try:
            yield
        finally:
            # (SQLAlchemy keeps a listener that has fired its `once` registered)
            if event.contains(self.db, "before_commit", sign):  # pragma: no branch
                event.remove(self.db, "before_commit", sign)

    def has_entry(self, transaction_id: UUID) -> bool:
        return (
            self.db.execute(
                select(col(Transaction.id)).where(
                    col(Transaction.user_id) == self.uid, col(Transaction.id) == transaction_id
                )
            ).first()
            is not None
        )

    def entry_revision(self, transaction_id: UUID) -> int:
        """The revision that last changed an entry in any way: itself, its lines, tags, gift, or its envelopes."""

        def ids(model: Any, column: Any) -> list[str]:
            found = self.db.execute(
                select(model.id).where(model.user_id == self.uid, column == transaction_id)
            ).scalars()
            return [i.hex for i in found]

        moves = ids(Move, col(Move.transaction_id))
        legs = [
            i.hex
            for i in self.db.execute(
                select(col(Leg.id)).where(col(Leg.user_id) == self.uid, col(Leg.move_id).in_([UUID(m) for m in moves]))
            ).scalars()
        ]
        c = col(SyncChange.row_key)
        table = col(SyncChange.table_name)
        rows = {
            "transactions": [transaction_id.hex],
            "postings": ids(Posting, col(Posting.transaction_id)),
            "dealings": ids(Dealing, col(Dealing.transaction_id)),
            "moves": moves,
            "legs": legs,
        }
        # A tag taken off is known only by its key, which begins with the entry's.
        matches = [and_(table == "transaction_tags", c.startswith(f"{transaction_id.hex}:"))]
        matches += [and_(table == name, c.in_(keys)) for name, keys in rows.items() if keys]
        return (
            self.db.execute(
                select(func.max(SyncChange.revision)).where(col(SyncChange.user_id) == self.uid, or_(*matches))
            ).scalar_one()
            or 0
        )

    def start_again(self, keep_profile: bool) -> None:
        """After the books were erased: forget every change, so the next revision belongs to a new epoch and phones
        download afresh. The profile outlives the books, so it is listed again. Nothing is committed."""
        self.db.execute(delete(SyncChange).where(col(SyncChange.user_id) == self.uid))
        self.db.execute(delete(SyncState).where(col(SyncState.user_id) == self.uid))
        if keep_profile:
            self.db.execute(
                update(Profile).where(col(Profile.user_id) == self.uid).values(currency=col(Profile.currency))
            )
