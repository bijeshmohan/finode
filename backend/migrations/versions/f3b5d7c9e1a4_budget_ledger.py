"""The budget as a ledger: moves and legs

Revision ID: f3b5d7c9e1a4
Revises: e2a4c6b8d0f3
Create Date: 2026-12-22 10:00:00.000000

The budget becomes a ledger of its own in the person's book (the owner's rule, 2026-12-22): `envelopes` are its
accounts, `moves` its transactions and `legs` its postings. Every book gets finode's three envelopes: Inflow,
Unallocated and Outflow.

- Each fill or move (`envelope_moves`) becomes a move with the same id and two legs; its empty side is Unallocated.
- Each entry that moved money across the budget's edge gets a move of its own, whenever it was: from its envelope split
  (`envelope_spends`), the rest from or into Unallocated, and the other side Outflow or Inflow.

No balance changes, and the upgrade checks it before the old tables go: every envelope holds what it held, and
Unallocated and the envelopes together hold what the budget's accounts do. If not, it stops and changes nothing (on
Postgres; SQLite cannot take back what it created, so restore the copy).
"""

from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f3b5d7c9e1a4"
down_revision: str | Sequence[str] | None = "e2a4c6b8d0f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ZERO = Decimal(0)
BUDGET_KEYS = ("assets.cash", "liabilities.cards", "assets.contacts", "liabilities.contacts")
SYSTEM = (
    ("inflow", "Inflow", "hand-coins", "Money that came into the budget"),
    ("unallocated", "Unallocated", "wallet", "Money not in an envelope yet"),
    ("outflow", "Outflow", "receipt", "Money that left the budget"),
)
MONEY = sa.Numeric(24, 8)


def _stamps() -> list:
    return [sa.column(name, sa.DateTime(timezone=True)) for name in ("created", "updated")]


def _ids(*names: str) -> list:
    return [sa.column(name, sa.Uuid()) for name in names]


books = sa.table("books", *_stamps(), *_ids("id", "user_id"), sa.column("name", sa.String()))
accounts = sa.table("accounts", *_ids("id", "user_id"), sa.column("type", sa.String()))
transactions = sa.table("transactions", *_ids("id", "user_id", "book_id"), sa.column("date", sa.Date()))
postings = sa.table(
    "postings",
    *_ids("id", "user_id", "transaction_id", "account_id"),
    sa.column("side", sa.String()),
    sa.column("amount", MONEY),
)
envelopes = sa.table(
    "envelopes",
    *_stamps(),
    *_ids("id", "user_id", "book_id"),
    *(sa.column(c, sa.String()) for c in ("name", "details", "icon", "system_key")),
)
old_moves = sa.table(
    "envelope_moves",
    *_stamps(),
    *_ids("id", "user_id", "from_envelope_id", "to_envelope_id"),
    sa.column("date", sa.Date()),
    sa.column("amount", MONEY),
    sa.column("note", sa.String()),
)
old_spends = sa.table(
    "envelope_spends", *_stamps(), *_ids("id", "user_id", "transaction_id", "envelope_id"), sa.column("amount", MONEY)
)
moves = sa.table(
    "moves",
    *_stamps(),
    *_ids("id", "user_id", "book_id", "transaction_id"),
    sa.column("date", sa.Date()),
    sa.column("note", sa.String()),
)
legs = sa.table(
    "legs", *_stamps(), *_ids("id", "user_id", "book_id", "move_id", "envelope_id"), sa.column("amount", MONEY)
)


def _insert(conn: sa.Connection, table: sa.TableClause, rows: list[dict]) -> None:
    for start in range(0, len(rows), 1000):
        conn.execute(sa.insert(table), rows[start : start + 1000])


def _stamped(now: datetime, **values: object) -> dict:
    return {"id": uuid4(), "created": now, "updated": now, **values}


def _create_tables() -> None:
    op.create_table(
        "moves",
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("book_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=True),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint(["book_id", "user_id"], ["books.id", "books.user_id"], name="fk_moves_book"),
        sa.ForeignKeyConstraint(
            ["transaction_id", "book_id"], ["transactions.id", "transactions.book_id"], name="fk_moves_transaction_book"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "book_id", name="uq_moves_id_book"),
    )
    op.create_index(op.f("ix_moves_user_id"), "moves", ["user_id"], unique=False)
    op.create_index(op.f("ix_moves_book_id"), "moves", ["book_id"], unique=False)
    op.create_index("uq_moves_transaction", "moves", ["transaction_id"], unique=True)
    op.create_table(
        "legs",
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("book_id", sa.Uuid(), nullable=False),
        sa.Column("move_id", sa.Uuid(), nullable=False),
        sa.Column("envelope_id", sa.Uuid(), nullable=False),
        sa.Column("amount", MONEY, nullable=False),
        sa.CheckConstraint("amount <> 0", name="ck_legs_not_zero"),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint(["move_id", "book_id"], ["moves.id", "moves.book_id"], name="fk_legs_move_book"),
        sa.ForeignKeyConstraint(
            ["envelope_id", "book_id"], ["envelopes.id", "envelopes.book_id"], name="fk_legs_envelope_book"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("move_id", "envelope_id", name="uq_legs_move_envelope"),
    )
    op.create_index(op.f("ix_legs_user_id"), "legs", ["user_id"], unique=False)
    op.create_index(op.f("ix_legs_envelope_id"), "legs", ["envelope_id"], unique=False)
    if op.get_bind().dialect.name == "postgresql":
        # Supabase's data API can reach every table in `public`; finode never uses it, and connects as the tables'
        # owner, which this does not hold back.
        op.execute("ALTER TABLE moves ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE legs ENABLE ROW LEVEL SECURITY")


def _envelopes_into_books(conn: sa.Connection, now: datetime) -> None:
    """Every envelope goes in its person's book (made for someone who has envelopes and nothing else), and every book
    gets finode's three."""
    without = conn.execute(
        sa.select(envelopes.c.user_id).distinct().where(envelopes.c.user_id.not_in(sa.select(books.c.user_id)))
    )
    _insert(conn, books, [_stamped(now, user_id=u, name="My book") for u in without.scalars().all()])

    op.add_column("envelopes", sa.Column("book_id", sa.Uuid(), nullable=True))
    op.add_column("envelopes", sa.Column("system_key", sa.String(length=20), nullable=True))
    conn.execute(
        sa.update(envelopes).values(
            book_id=sa.select(books.c.id).where(books.c.user_id == envelopes.c.user_id).scalar_subquery()
        )
    )
    with op.batch_alter_table("envelopes") as batch:
        batch.alter_column("book_id", existing_type=sa.Uuid(), nullable=False)
        batch.create_unique_constraint("uq_envelopes_id_book", ["id", "book_id"])
        batch.create_foreign_key("fk_envelopes_book", "books", ["book_id", "user_id"], ["id", "user_id"])
        batch.create_check_constraint(
            "ck_envelopes_system_key", "system_key IS NULL OR system_key IN ('inflow', 'unallocated', 'outflow')"
        )
    op.create_index(op.f("ix_envelopes_book_id"), "envelopes", ["book_id"], unique=False)
    op.create_index(
        "uq_envelopes_book_system_key",
        "envelopes",
        ["book_id", "system_key"],
        unique=True,
        sqlite_where=sa.text("system_key IS NOT NULL"),
        postgresql_where=sa.text("system_key IS NOT NULL"),
    )
    _insert(
        conn,
        envelopes,
        [
            _stamped(now, user_id=b.user_id, book_id=b.id, name=name, icon=icon, details=details, system_key=key)
            for b in conn.execute(sa.select(books.c.id, books.c.user_id)).all()
            for key, name, icon, details in SYSTEM
        ],
    )


def _flows(conn: sa.Connection) -> dict[UUID, Decimal]:
    """What each entry moved across the budget's edge: below zero out of it, above zero into it."""
    flows: dict[UUID, Decimal] = {}
    lines = conn.execute(
        sa.select(postings.c.transaction_id, postings.c.side, postings.c.amount)
        .join(accounts, accounts.c.id == postings.c.account_id)
        .where(accounts.c.type.in_(BUDGET_KEYS))
    )
    for transaction_id, side, amount in lines:
        flows[transaction_id] = flows.get(transaction_id, ZERO) + (amount if side == "DEBIT" else -amount)
    return flows


def _total(rows: Iterable[tuple[UUID, Decimal]]) -> dict[UUID, Decimal]:
    totals: dict[UUID, Decimal] = {}
    for key, amount in rows:
        totals[key] = totals.get(key, ZERO) + amount
    return {key: total for key, total in totals.items() if total != 0}


def _check(conn: sa.Connection, before: dict[UUID, Decimal], cash: dict[UUID, Decimal]) -> None:
    rows = conn.execute(
        sa.select(legs.c.user_id, legs.c.move_id, legs.c.envelope_id, legs.c.amount, envelopes.c.system_key).join(
            envelopes, envelopes.c.id == legs.c.envelope_id
        )
    ).all()
    if _total((r.move_id, r.amount) for r in rows):
        raise RuntimeError("some moves' legs do not add up to zero; nothing was changed")
    if _total((r.envelope_id, r.amount) for r in rows if r.system_key is None) != before:
        raise RuntimeError("an envelope would not hold what it held; nothing was changed")
    if _total((r.user_id, r.amount) for r in rows if r.system_key not in ("inflow", "outflow")) != cash:
        raise RuntimeError("the envelopes would not hold what the budget's accounts do; nothing was changed")


def upgrade() -> None:
    conn = op.get_bind()
    now = datetime.now(UTC)
    _envelopes_into_books(conn, now)
    _create_tables()

    system = {
        (r.user_id, r.system_key): r.id
        for r in conn.execute(
            sa.select(envelopes.c.user_id, envelopes.c.system_key, envelopes.c.id).where(
                envelopes.c.system_key.is_not(None)
            )
        )
    }
    book_of = {r.user_id: r.id for r in conn.execute(sa.select(books.c.user_id, books.c.id))}
    made_moves: list[dict] = []
    made_legs: list[dict] = []
    before: list[tuple[UUID, Decimal]] = []

    def add_legs(user_id: UUID, move_id: UUID, amounts: dict[UUID, Decimal]) -> None:
        made_legs.extend(
            _stamped(now, user_id=user_id, book_id=book_of[user_id], move_id=move_id, envelope_id=e, amount=amount)
            for e, amount in amounts.items()
            if amount != 0
        )

    for m in conn.execute(sa.select(old_moves)):
        made_moves.append(
            {
                "id": m.id,
                "created": m.created,
                "updated": m.updated,
                "user_id": m.user_id,
                "book_id": book_of[m.user_id],
                "transaction_id": None,
                "date": m.date,
                "note": m.note,
            }
        )
        unallocated = system[m.user_id, "unallocated"]
        add_legs(
            m.user_id, m.id, {m.from_envelope_id or unallocated: -m.amount, m.to_envelope_id or unallocated: m.amount}
        )
        before += [(e, v) for e, v in ((m.from_envelope_id, -m.amount), (m.to_envelope_id, m.amount)) if e is not None]

    split: dict[UUID, dict[UUID, Decimal]] = {}
    for transaction_id, envelope_id, amount in conn.execute(
        sa.select(old_spends.c.transaction_id, old_spends.c.envelope_id, old_spends.c.amount)
    ):
        parts = split.setdefault(transaction_id, {})
        parts[envelope_id] = parts.get(envelope_id, ZERO) - amount
        before.append((envelope_id, -amount))
    flows = _flows(conn)
    cash: list[tuple[UUID, Decimal]] = []
    for t in conn.execute(sa.select(transactions)):
        flow = flows.get(t.id, ZERO)
        cash.append((t.user_id, flow))
        amounts = dict(split.get(t.id, {}))
        if flow != 0:
            amounts[system[t.user_id, "outflow" if flow < 0 else "inflow"]] = -flow
        amounts[system[t.user_id, "unallocated"]] = -sum(amounts.values(), ZERO)
        if not any(amounts.values()):
            continue
        move = _stamped(now, user_id=t.user_id, book_id=t.book_id, transaction_id=t.id, date=t.date, note=None)
        made_moves.append(move)
        add_legs(t.user_id, move["id"], amounts)

    _insert(conn, moves, made_moves)
    _insert(conn, legs, made_legs)
    _check(conn, _total(before), _total(cash))
    op.drop_table("envelope_spends")
    op.drop_table("envelope_moves")


def downgrade() -> None:
    conn = op.get_bind()
    op.create_table(
        "envelope_moves",
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("from_envelope_id", sa.Uuid(), nullable=True),
        sa.Column("to_envelope_id", sa.Uuid(), nullable=True),
        sa.Column("amount", MONEY, nullable=False),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.CheckConstraint("amount > 0", name="ck_envelope_moves_positive"),
        sa.CheckConstraint(
            "from_envelope_id IS NOT NULL OR to_envelope_id IS NOT NULL", name="ck_envelope_moves_one_side"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint(["from_envelope_id"], ["envelopes.id"]),
        sa.ForeignKeyConstraint(["to_envelope_id"], ["envelopes.id"]),
        sa.PrimaryKeyConstraint("id", name="pk_envelope_moves_envelope"),
    )
    for name in ("user_id", "date", "from_envelope_id", "to_envelope_id"):
        op.create_index(f"ix_envelope_moves_{name}", "envelope_moves", [name], unique=False)
    op.create_table(
        "envelope_spends",
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("envelope_id", sa.Uuid(), nullable=False),
        sa.Column("amount", MONEY, nullable=False),
        sa.CheckConstraint("amount <> 0", name="ck_envelope_spends_not_zero"),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"]),
        sa.ForeignKeyConstraint(["envelope_id"], ["envelopes.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for name in ("user_id", "transaction_id", "envelope_id"):
        op.create_index(op.f(f"ix_envelope_spends_{name}"), "envelope_spends", [name], unique=False)

    rows = conn.execute(
        sa.select(moves, legs.c.envelope_id, legs.c.amount, envelopes.c.system_key)
        .join(legs, legs.c.move_id == moves.c.id)
        .join(envelopes, envelopes.c.id == legs.c.envelope_id)
    ).all()
    fills: dict[UUID, dict] = {}
    spends: list[dict] = []
    for r in rows:
        own = r.envelope_id if r.system_key is None else None
        if r.transaction_id is None:
            fill = fills.setdefault(
                r.id,
                {
                    "id": r.id,
                    "created": r.created,
                    "updated": r.updated,
                    "user_id": r.user_id,
                    "date": r.date,
                    "note": r.note,
                },
            )
            fill["to_envelope_id" if r.amount > 0 else "from_envelope_id"] = own
            fill["amount"] = abs(r.amount)
        elif own is not None:
            spends.append(
                _stamped(
                    r.created, user_id=r.user_id, transaction_id=r.transaction_id, envelope_id=own, amount=-r.amount
                )
            )
    _insert(conn, old_moves, list(fills.values()))
    _insert(conn, old_spends, spends)
    op.drop_table("legs")
    op.drop_table("moves")
    conn.execute(sa.delete(envelopes).where(envelopes.c.system_key.is_not(None)))
    op.drop_index("uq_envelopes_book_system_key", table_name="envelopes")
    op.drop_index(op.f("ix_envelopes_book_id"), table_name="envelopes")
    with op.batch_alter_table("envelopes") as batch:
        batch.drop_constraint("ck_envelopes_system_key", type_="check")
        batch.drop_constraint("fk_envelopes_book", type_="foreignkey")
        batch.drop_constraint("uq_envelopes_id_book", type_="unique")
        batch.drop_column("system_key")
        batch.drop_column("book_id")
