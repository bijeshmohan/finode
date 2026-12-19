"""Envelopes become their own table, apart from categories

Revision ID: b9d1f3a5c7e0
Revises: a8c0e2f4b6d9
Create Date: 2026-12-19 17:00:00.000000

Categories and envelopes are two unrelated things (docs/developer/categories-and-envelopes.md, the owner's rule
2026-12-19). Until now an envelope was a spending category, and what left it was every line in that category. Now:

1. Every spending category but the built-in Uncategorised becomes an envelope with the same id, name, icon, colour and
   details (closed ones closed); `envelope_moves` points at the envelopes.
2. What each envelope counted as spent becomes stored envelope spends (`envelope_spends`): for each entry that touches
   a budget account, dated on or after the person's first fill, each spending category's lines outside the budget (an
   expense or income line scaled to the part that crossed Cash and Credit, as `budget.mixed_shares` did; a Reserve or
   Loan line beside one left out) add up to one spend of its envelope. A refund is a negative spend. So every
   envelope's balance and Unallocated are what they were.

Categories stay as they are (they no longer drive the budget). The downgrade puts the envelopes back as categories:
the moves point at categories again, an envelope made since becomes a spending category, and the spends go.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "b9d1f3a5c7e0"
down_revision: str | Sequence[str] | None = "a8c0e2f4b6d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Copied from services/account_types.py as they stand today: a migration never reads the app's code.
BUDGET_KEYS = {"assets.cash", "liabilities.cards", "assets.contacts", "liabilities.contacts"}
OUTSIDE_KEYS = {"assets.investment", "liabilities.loan", "assets.contacts.outside", "liabilities.contacts.outside"}
ZERO = Decimal(0)

categories = sa.table(
    "budget_categories",
    sa.column("id", sa.Uuid()),
    sa.column("user_id", sa.Uuid()),
    sa.column("name", sa.String()),
    sa.column("details", sa.String()),
    sa.column("kind", sa.String()),
    sa.column("system_key", sa.String()),
    sa.column("closed_on", sa.Date()),
    sa.column("icon", sa.String()),
    sa.column("tint", sa.String()),
    sa.column("created", sa.DateTime(timezone=True)),
    sa.column("updated", sa.DateTime(timezone=True)),
)
envelopes = sa.table(
    "envelopes",
    sa.column("id", sa.Uuid()),
    sa.column("user_id", sa.Uuid()),
    sa.column("name", sa.String()),
    sa.column("details", sa.String()),
    sa.column("icon", sa.String()),
    sa.column("tint", sa.String()),
    sa.column("closed_on", sa.Date()),
    sa.column("created", sa.DateTime(timezone=True)),
    sa.column("updated", sa.DateTime(timezone=True)),
)
spends = sa.table(
    "envelope_spends",
    sa.column("id", sa.Uuid()),
    sa.column("user_id", sa.Uuid()),
    sa.column("transaction_id", sa.Uuid()),
    sa.column("envelope_id", sa.Uuid()),
    sa.column("amount", sa.Numeric(24, 8)),
    sa.column("created", sa.DateTime(timezone=True)),
    sa.column("updated", sa.DateTime(timezone=True)),
)
accounts = sa.table(
    "accounts",
    sa.column("id", sa.Uuid()),
    sa.column("user_id", sa.Uuid()),
    sa.column("parent_id", sa.Uuid()),
    sa.column("name", sa.String()),
    sa.column("type", sa.String()),
)
postings = sa.table(
    "postings",
    sa.column("user_id", sa.Uuid()),
    sa.column("transaction_id", sa.Uuid()),
    sa.column("account_id", sa.Uuid()),
    sa.column("side", sa.String()),
    sa.column("amount", sa.Numeric(24, 8)),
    sa.column("category_id", sa.Uuid()),
)
transactions = sa.table("transactions", sa.column("id", sa.Uuid()), sa.column("date", sa.Date()))
moves = sa.table(
    "envelope_moves",
    sa.column("user_id", sa.Uuid()),
    sa.column("date", sa.Date()),
)
profiles = sa.table("profiles", sa.column("user_id", sa.Uuid()), sa.column("currency", sa.String()))

# The currencies finode knows whose amounts have other than two decimals (finode/currencies.py, copied).
PLACES = {
    "BHD": 3,
    "BIF": 0,
    "CLP": 0,
    "DJF": 0,
    "GNF": 0,
    "IQD": 3,
    "ISK": 0,
    "JOD": 3,
    "JPY": 0,
    "KMF": 0,
    "KRW": 0,
    "KWD": 3,
    "LYD": 3,
    "OMR": 3,
    "PYG": 0,
    "RWF": 0,
    "TND": 3,
    "UGX": 0,
    "VND": 0,
    "VUV": 0,
    "XAF": 0,
    "XOF": 0,
    "XPF": 0,
}


def _spends_of(conn: sa.Connection, user_id: UUID, envelope_ids: set[UUID], places: int) -> dict[tuple, Decimal]:
    """What each envelope counted as spent in each entry, as the envelopes read it before this migration."""
    first = conn.execute(sa.select(sa.func.min(moves.c.date)).where(moves.c.user_id == user_id)).scalar()
    if first is None:
        return {}
    rows = conn.execute(
        sa.select(accounts.c.id, accounts.c.parent_id, accounts.c.name, accounts.c.type).where(
            accounts.c.user_id == user_id
        )
    ).all()
    in_budget = {r.id for r in rows if r.type in BUDGET_KEYS}
    outside = {r.id for r in rows if r.type in OUTSIDE_KEYS}
    books = {r.id for r in rows if r.parent_id is None and r.name in ("Expenses", "Income")}
    lines = conn.execute(
        sa.select(
            postings.c.transaction_id, postings.c.account_id, postings.c.side, postings.c.amount, postings.c.category_id
        )
        .join(transactions, transactions.c.id == postings.c.transaction_id)
        .where(postings.c.user_id == user_id, transactions.c.date >= first)
    ).all()
    by_entry: dict[UUID, list] = {}
    for line in lines:
        by_entry.setdefault(line.transaction_id, []).append(line)
    unit = Decimal(1).scaleb(-places)
    found: dict[tuple, Decimal] = {}

    def signed(line) -> Decimal:
        amount = Decimal(str(line.amount))
        return amount if line.side == "DEBIT" else -amount

    for transaction_id, entry in by_entry.items():
        if not any(p.account_id in in_budget for p in entry):
            continue
        values: dict[int, Decimal] = {}
        ignored: set[int] = set()
        book_lines = [i for i, p in enumerate(entry) if p.account_id in books]
        outside_lines = [i for i, p in enumerate(entry) if p.account_id in outside]
        if book_lines and outside_lines:  # budget.mixed_shares: only what crossed Cash and Credit counts
            ignored.update(outside_lines)
            net = sum((signed(p) for p in entry if p.account_id in in_budget), ZERO)
            total = sum((signed(entry[i]) for i in book_lines), ZERO)
            if total != 0:
                share = min(Decimal(1), max(ZERO, -net / total))
                left = (total * share).quantize(unit)
                for n, i in enumerate(book_lines):
                    value = left if n == len(book_lines) - 1 else (signed(entry[i]) * share).quantize(unit)
                    values[i] = value
                    left -= value
        for i, p in enumerate(entry):
            if p.account_id in in_budget or i in ignored or p.category_id not in envelope_ids:
                continue
            key = (transaction_id, p.category_id)
            found[key] = found.get(key, ZERO) + values.get(i, signed(p))
    return {k: v for k, v in found.items() if v != 0}


def upgrade() -> None:
    op.create_table(
        "envelopes",
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("details", sa.String(length=200), nullable=True),
        sa.Column("icon", sa.String(length=40), nullable=False),
        sa.Column("tint", sa.String(length=12), nullable=True),
        sa.Column("closed_on", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_envelopes_user_id"), "envelopes", ["user_id"], unique=False)
    op.create_table(
        "envelope_spends",
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("envelope_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(24, 8), nullable=False),
        sa.CheckConstraint("amount <> 0", name="ck_envelope_spends_not_zero"),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"]),
        sa.ForeignKeyConstraint(["envelope_id"], ["envelopes.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_envelope_spends_user_id"), "envelope_spends", ["user_id"], unique=False)
    op.create_index(op.f("ix_envelope_spends_transaction_id"), "envelope_spends", ["transaction_id"], unique=False)
    op.create_index(op.f("ix_envelope_spends_envelope_id"), "envelope_spends", ["envelope_id"], unique=False)

    conn = op.get_bind()
    now = datetime.now(UTC)
    rows = conn.execute(
        sa.select(
            categories.c.id,
            categories.c.user_id,
            categories.c.name,
            categories.c.details,
            categories.c.icon,
            categories.c.tint,
            categories.c.closed_on,
        ).where(categories.c.kind == "spending", categories.c.system_key.is_(None))
    ).all()
    if rows:
        op.bulk_insert(
            envelopes,
            [
                {
                    "id": r.id,
                    "user_id": r.user_id,
                    "name": r.name,
                    "details": r.details,
                    "icon": r.icon,
                    "tint": r.tint,
                    "closed_on": r.closed_on,
                    "created": now,
                    "updated": now,
                }
                for r in rows
            ],
        )
    by_user: dict[UUID, set[UUID]] = {}
    for r in rows:
        by_user.setdefault(r.user_id, set()).add(r.id)
    currency = dict(conn.execute(sa.select(profiles.c.user_id, profiles.c.currency)).all())
    made = []
    for user_id, ids in by_user.items():
        places = PLACES.get(currency.get(user_id) or "INR", 2)
        for (transaction_id, envelope_id), amount in _spends_of(conn, user_id, ids, places).items():
            made.append(
                {
                    "id": uuid4(),
                    "user_id": user_id,
                    "transaction_id": transaction_id,
                    "envelope_id": envelope_id,
                    "amount": amount,
                    "created": now,
                    "updated": now,
                }
            )
    if made:
        op.bulk_insert(spends, made)

    _rebuild_moves("category", "envelope", "envelopes")


def _rebuild_moves(old: str, new: str, table: str) -> None:
    """envelope_moves again with its two sides named `from_<new>_id` / `to_<new>_id` and pointing at `table`, every
    row kept. A new table copied across, so the foreign keys and the check are made afresh on SQLite and Postgres."""
    op.create_table(
        "envelope_moves_new",
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(f"from_{new}_id", sa.Uuid(), nullable=True),
        sa.Column(f"to_{new}_id", sa.Uuid(), nullable=True),
        sa.Column("amount", sa.Numeric(24, 8), nullable=False),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.CheckConstraint("amount > 0", name="ck_envelope_moves_positive"),
        sa.CheckConstraint(f"from_{new}_id IS NOT NULL OR to_{new}_id IS NOT NULL", name="ck_envelope_moves_one_side"),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint([f"from_{new}_id"], [f"{table}.id"]),
        sa.ForeignKeyConstraint([f"to_{new}_id"], [f"{table}.id"]),
        # Named after the columns, not the table, so a later rebuild (the downgrade) does not clash with it.
        sa.PrimaryKeyConstraint("id", name=f"pk_envelope_moves_{new}"),
    )
    op.execute(
        "INSERT INTO envelope_moves_new (created, updated, id, user_id, date, "
        f"from_{new}_id, to_{new}_id, amount, note) "
        f"SELECT created, updated, id, user_id, date, from_{old}_id, to_{old}_id, amount, note FROM envelope_moves"
    )
    for name in ("user_id", "date", f"from_{old}_id", f"to_{old}_id"):
        op.drop_index(f"ix_envelope_moves_{name}", table_name="envelope_moves")
    op.drop_table("envelope_moves")
    op.rename_table("envelope_moves_new", "envelope_moves")
    for name in ("user_id", "date", f"from_{new}_id", f"to_{new}_id"):
        op.create_index(f"ix_envelope_moves_{name}", "envelope_moves", [name], unique=False)


def downgrade() -> None:
    conn = op.get_bind()
    now = datetime.now(UTC)
    known = {r.id for r in conn.execute(sa.select(categories.c.id)).all()}
    made = [
        {
            "id": r.id,
            "user_id": r.user_id,
            "name": r.name,
            "details": r.details,
            "kind": "spending",
            "system_key": None,
            "closed_on": r.closed_on,
            "icon": r.icon,
            "tint": r.tint,
            "created": now,
            "updated": now,
        }
        for r in conn.execute(sa.select(envelopes)).all()
        if r.id not in known
    ]
    if made:
        op.bulk_insert(categories, made)
    _rebuild_moves("envelope", "category", "budget_categories")
    op.drop_index(op.f("ix_envelope_spends_envelope_id"), table_name="envelope_spends")
    op.drop_index(op.f("ix_envelope_spends_transaction_id"), table_name="envelope_spends")
    op.drop_index(op.f("ix_envelope_spends_user_id"), table_name="envelope_spends")
    op.drop_table("envelope_spends")
    op.drop_index(op.f("ix_envelopes_user_id"), table_name="envelopes")
    op.drop_table("envelopes")
