"""Credit Dues: finode's own envelope for what is owed on Credit accounts

Revision ID: d8f2a6c4e1b3
Revises: c1e7a9d4f2b8
Create Date: 2026-12-23 09:00:00.000000

Every book gets a fourth envelope of finode's own, Credit Dues (the owner's rule, 2026-12-23). What an entry adds
to what is owed on Credit accounts goes into it, and a repayment comes out of it. So the move of each entry that
changed what is owed gets a leg there, and its Outflow or Inflow leg says only what left or reached the Cash accounts;
a repayment, which had no move, gets one.

Unallocated and the person's envelopes are not touched. The upgrade checks that every move still adds up to zero and
that the new envelope holds what is owed, and otherwise stops and changes nothing (on Postgres; SQLite cannot take back
what it created, so restore the copy).
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d8f2a6c4e1b3"
down_revision: str | Sequence[str] | None = "c1e7a9d4f2b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ZERO = Decimal(0)
CASH, CREDIT = "assets.cash", "liabilities.cards"
MONEY = sa.Numeric(24, 8)
CHUNK = 1000


def _stamps() -> list:
    return [sa.column(name, sa.DateTime(timezone=True)) for name in ("created", "updated")]


def _ids(*names: str) -> list:
    return [sa.column(name, sa.Uuid()) for name in names]


books = sa.table("books", *_ids("id", "user_id"))
accounts = sa.table("accounts", *_ids("id"), sa.column("type", sa.String()))
transactions = sa.table("transactions", *_ids("id", "user_id", "book_id"), sa.column("date", sa.Date()))
postings = sa.table(
    "postings", *_ids("transaction_id", "account_id"), sa.column("side", sa.String()), sa.column("amount", MONEY)
)
envelopes = sa.table(
    "envelopes",
    *_stamps(),
    *_ids("id", "user_id", "book_id"),
    *(sa.column(c, sa.String()) for c in ("name", "details", "system_key")),
)
moves = sa.table("moves", *_stamps(), *_ids("id", "user_id", "book_id", "transaction_id"), sa.column("date", sa.Date()))
legs = sa.table(
    "legs", *_stamps(), *_ids("id", "user_id", "book_id", "move_id", "envelope_id"), sa.column("amount", MONEY)
)


def _insert(conn: sa.Connection, table: sa.TableClause, rows: list[dict]) -> None:
    for start in range(0, len(rows), CHUNK):
        conn.execute(sa.insert(table), rows[start : start + CHUNK])


def _delete(conn: sa.Connection, table: sa.TableClause, ids: list[UUID]) -> None:
    for start in range(0, len(ids), CHUNK):
        conn.execute(sa.delete(table).where(table.c.id.in_(ids[start : start + CHUNK])))


def _stamped(now: datetime, **values: object) -> dict:
    return {"id": uuid4(), "created": now, "updated": now, **values}


def _allow(keys: str) -> None:
    with op.batch_alter_table("envelopes") as batch:
        batch.drop_constraint("ck_envelopes_system_key", type_="check")
        batch.create_check_constraint("ck_envelopes_system_key", f"system_key IS NULL OR system_key IN ({keys})")


def _own(conn: sa.Connection) -> dict[tuple[UUID, str], UUID]:
    """finode's own envelopes, by book and key."""
    rows = conn.execute(
        sa.select(envelopes.c.book_id, envelopes.c.system_key, envelopes.c.id).where(
            envelopes.c.system_key.is_not(None)
        )
    )
    return {(r.book_id, r.system_key): r.id for r in rows}


def _edge_legs(conn: sa.Connection) -> dict[UUID, list[sa.Row]]:
    """The Inflow and Outflow legs, by move."""
    found: dict[UUID, list[sa.Row]] = {}
    for leg in conn.execute(
        sa.select(legs.c.id, legs.c.move_id, legs.c.amount)
        .join(envelopes, envelopes.c.id == legs.c.envelope_id)
        .where(envelopes.c.system_key.in_(("inflow", "outflow")))
    ):
        found.setdefault(leg.move_id, []).append(leg)
    return found


def _changes(conn: sa.Connection) -> dict[UUID, tuple[Decimal, Decimal]]:
    """For each entry that changed what is owed on Credit accounts: what reached the Cash accounts (below zero: left
    them) and how much more is owed."""
    found: dict[UUID, tuple[Decimal, Decimal]] = {}
    for transaction_id, side, amount, kind in conn.execute(
        sa.select(postings.c.transaction_id, postings.c.side, postings.c.amount, accounts.c.type)
        .join(accounts, accounts.c.id == postings.c.account_id)
        .where(accounts.c.type.in_((CASH, CREDIT)))
    ):
        cash, owed = found.get(transaction_id, (ZERO, ZERO))
        signed = amount if side == "DEBIT" else -amount
        found[transaction_id] = (cash + signed, owed) if kind == CASH else (cash, owed - signed)
    return {t: (cash, owed) for t, (cash, owed) in found.items() if owed != 0}


def _check(conn: sa.Connection, owed: dict[UUID, Decimal]) -> None:
    totals: dict[UUID, Decimal] = {}
    held: dict[UUID, Decimal] = {}
    for move_id, book_id, amount, key in conn.execute(
        sa.select(legs.c.move_id, legs.c.book_id, legs.c.amount, envelopes.c.system_key).join(
            envelopes, envelopes.c.id == legs.c.envelope_id
        )
    ):
        totals[move_id] = totals.get(move_id, ZERO) + amount
        if key == "credit":
            held[book_id] = held.get(book_id, ZERO) + amount
    if any(totals.values()):
        raise RuntimeError("some moves' legs do not add up to zero; nothing was changed")
    if {b: v for b, v in held.items() if v} != {b: v for b, v in owed.items() if v}:
        raise RuntimeError("Credit Dues would not hold what is owed; nothing was changed")


def upgrade() -> None:
    conn = op.get_bind()
    now = datetime.now(UTC)
    _allow("'inflow', 'unallocated', 'outflow', 'credit'")
    _insert(
        conn,
        envelopes,
        [
            _stamped(
                now,
                user_id=b.user_id,
                book_id=b.id,
                name="Credit Dues",
                details="Money kept for what you owe on credit",
                system_key="credit",
            )
            for b in conn.execute(sa.select(books.c.id, books.c.user_id)).all()
        ],
    )
    changes = _changes(conn)
    if not changes:
        return
    own = _own(conn)
    edge = _edge_legs(conn)
    move_of = {
        r.transaction_id: r.id
        for r in conn.execute(sa.select(moves.c.id, moves.c.transaction_id).where(moves.c.transaction_id.is_not(None)))
    }
    new_moves: list[dict] = []
    new_legs: list[dict] = []
    gone: list[UUID] = []
    total_owed: dict[UUID, Decimal] = {}
    for t in conn.execute(sa.select(transactions)).all():
        if t.id not in changes:
            continue
        cash, owed = changes[t.id]
        total_owed[t.book_id] = total_owed.get(t.book_id, ZERO) + owed
        move_id = move_of.get(t.id)
        if move_id is None:
            move = _stamped(now, user_id=t.user_id, book_id=t.book_id, transaction_id=t.id, date=t.date)
            new_moves.append(move)
            move_id = move["id"]
        gone += [leg.id for leg in edge.get(move_id, [])]
        for key, amount in (("outflow" if cash < 0 else "inflow", -cash), ("credit", owed)):
            if amount != 0:
                new_legs.append(
                    _stamped(
                        now,
                        user_id=t.user_id,
                        book_id=t.book_id,
                        move_id=move_id,
                        envelope_id=own[t.book_id, key],
                        amount=amount,
                    )
                )
    _delete(conn, legs, gone)
    _insert(conn, moves, new_moves)
    _insert(conn, legs, new_legs)
    _check(conn, total_owed)


def downgrade() -> None:
    conn = op.get_bind()
    now = datetime.now(UTC)
    own = _own(conn)
    edge = _edge_legs(conn)
    gone: list[UUID] = []
    new_legs: list[dict] = []
    for leg in conn.execute(
        sa.select(legs).join(envelopes, envelopes.c.id == legs.c.envelope_id).where(envelopes.c.system_key == "credit")
    ).all():
        # What is owed counts as having left the budget again: the two are one leg on the budget's edge.
        amount = leg.amount + sum((e.amount for e in edge.get(leg.move_id, [])), ZERO)
        gone += [leg.id, *(e.id for e in edge.get(leg.move_id, []))]
        if amount != 0:
            new_legs.append(
                _stamped(
                    now,
                    user_id=leg.user_id,
                    book_id=leg.book_id,
                    move_id=leg.move_id,
                    envelope_id=own[leg.book_id, "outflow" if amount > 0 else "inflow"],
                    amount=amount,
                )
            )
    _delete(conn, legs, gone)
    _insert(conn, legs, new_legs)
    conn.execute(sa.delete(moves).where(~sa.exists().where(legs.c.move_id == moves.c.id)))
    conn.execute(sa.delete(envelopes).where(envelopes.c.system_key == "credit"))
    _allow("'inflow', 'unallocated', 'outflow'")
