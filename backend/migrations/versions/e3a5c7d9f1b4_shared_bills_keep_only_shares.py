"""A shared bill keeps only its shares: who paid and its category are the entry's own lines

Revision ID: e3a5c7d9f1b4
Revises: d2f4b6c8e0a3
Create Date: 2026-12-22 22:00:00.000000

The owner always pays a bill they share (their choice, 2026-12-22), so `payments` said again what the entry's lines say:
which accounts the money left. The table goes, and so does `splits.category_id`, which the entry's Expenses line has.

No entry and nothing owed changes. What is no longer kept as such: the payments of a draft (none can be made since
2026-12-19), and that a contact paid towards a bill, which still shows in what they owe or are owed. The downgrade works
both out again from the books: a contact paid their share less what they owe, plus what they are owed.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e3a5c7d9f1b4"
down_revision: str | Sequence[str] | None = "d2f4b6c8e0a3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# SQLite makes a table again to change a column, and Alembic does not read a table's CHECKs back: they are said here.
CHECKS = (
    sa.CheckConstraint("total_amount > 0", name="ck_splits_total"),
    sa.CheckConstraint("split_method IN ('equal', 'exact', 'percentage', 'shares')", name="ck_splits_method"),
    sa.CheckConstraint("status IN ('draft', 'confirmed')", name="ck_splits_status"),
    sa.CheckConstraint("(status = 'confirmed') = (transaction_id IS NOT NULL)", name="ck_splits_confirmed_has_entry"),
)

ID, AMOUNT = sa.Uuid(), sa.Numeric(24, 8)
splits = sa.table("splits", *(sa.column(c, ID) for c in ("id", "user_id", "transaction_id", "category_id")))
shares = sa.table("shares", *(sa.column(c, ID) for c in ("split_id", "contact_id")), sa.column("share_amount", AMOUNT))
payments = sa.table(
    "payments",
    *(sa.column(c, ID) for c in ("id", "user_id", "split_id", "contact_id", "account_id")),
    sa.column("is_self", sa.Boolean()),
    sa.column("amount", AMOUNT),
    sa.column("created", sa.DateTime(timezone=True)),
)
obligations = sa.table(
    "obligations",
    *(sa.column(c, ID) for c in ("source_transaction_id", "contact_id")),
    sa.column("direction", sa.String()),
    sa.column("original_amount", AMOUNT),
)
postings = sa.table(
    "postings",
    *(sa.column(c, ID) for c in ("transaction_id", "account_id")),
    sa.column("side", sa.String()),
    sa.column("amount", AMOUNT),
)
accounts = sa.table(
    "accounts", *(sa.column(c, ID) for c in ("id", "parent_id", "contact_id")), sa.column("name", sa.String())
)


def upgrade() -> None:
    op.drop_table("payments")
    with op.batch_alter_table("splits", table_args=CHECKS) as batch:
        batch.drop_constraint("fk_splits_category_id", type_="foreignkey")
        batch.drop_column("category_id")


def _payments_from_the_books() -> list[dict]:
    """The rows `payments` had, worked out from each recorded bill's entry and what it left owed."""
    bind = op.get_bind()
    bills = {b.transaction_id: b for b in bind.execute(sa.select(splits).where(splits.c.transaction_id.is_not(None)))}
    paid: dict[tuple, Decimal] = {}  # (entry, contact, account) -> amount
    lines = (
        sa.select(postings.c.transaction_id, postings.c.account_id, sa.func.sum(postings.c.amount).label("amount"))
        .join(splits, splits.c.transaction_id == postings.c.transaction_id)
        .join(accounts, accounts.c.id == postings.c.account_id)
        .where(postings.c.side == "CREDIT", accounts.c.contact_id.is_(None))
        .group_by(postings.c.transaction_id, postings.c.account_id)
    )
    for line in bind.execute(lines):
        paid[line.transaction_id, None, line.account_id] = Decimal(line.amount)
    parts = sa.select(splits.c.transaction_id, shares.c.contact_id, shares.c.share_amount).join(
        shares, shares.c.split_id == splits.c.id
    )
    for part in bind.execute(parts.where(splits.c.transaction_id.is_not(None), shares.c.contact_id.is_not(None))):
        paid[part.transaction_id, part.contact_id, None] = Decimal(part.share_amount)
    owed = sa.select(obligations).join(splits, splits.c.transaction_id == obligations.c.source_transaction_id)
    for o in bind.execute(owed):
        sign = -1 if o.direction == "receivable" else 1
        paid[o.source_transaction_id, o.contact_id, None] += sign * Decimal(o.original_amount)
    now = datetime.now(UTC)
    return [
        {
            "id": uuid.uuid4(),
            "user_id": bills[entry].user_id,
            "split_id": bills[entry].id,
            "contact_id": contact,
            "account_id": account,
            "is_self": contact is None,
            "amount": amount,
            "created": now,
        }
        for (entry, contact, account), amount in paid.items()
        if amount > 0
    ]


def _categories_from_the_books() -> dict:
    """Each recorded bill's category: the one its entry's Expenses line is on, the largest when there are several."""
    parent = accounts.alias("parent")
    found = op.get_bind().execute(
        sa.select(splits.c.id, postings.c.account_id)
        .join(postings, postings.c.transaction_id == splits.c.transaction_id)
        .join(accounts, accounts.c.id == postings.c.account_id)
        .join(parent, parent.c.id == accounts.c.parent_id)
        .where(postings.c.side == "DEBIT", parent.c.parent_id.is_(None), parent.c.name == "Expenses")
        .order_by(postings.c.amount)
    )
    return {row.id: row.account_id for row in found}


def downgrade() -> None:
    with op.batch_alter_table("splits", table_args=CHECKS) as batch:
        batch.add_column(sa.Column("category_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key("fk_splits_category_id", "accounts", ["category_id"], ["id"])
    for split_id, category_id in _categories_from_the_books().items():
        op.execute(sa.update(splits).where(splits.c.id == split_id).values(category_id=category_id))
    op.create_table(
        "payments",
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("split_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=True),
        sa.Column("is_self", sa.Boolean(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=True),
        sa.Column("amount", sa.Numeric(24, 8), nullable=False),
        sa.CheckConstraint(
            "(is_self AND contact_id IS NULL AND account_id IS NOT NULL) "
            "OR (NOT is_self AND contact_id IS NOT NULL AND account_id IS NULL)",
            name="ck_payments_participant",
        ),
        sa.CheckConstraint("amount > 0", name="ck_payments_amount"),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint(["split_id"], ["splits.id"]),
        sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"]),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("split_id", "contact_id", name="uq_payments_contact"),
        sa.UniqueConstraint("split_id", "account_id", name="uq_payments_account"),
    )
    op.create_index("ix_payments_user", "payments", ["user_id"])
    op.create_index("ix_payments_split", "payments", ["split_id"])
    if rows := _payments_from_the_books():
        op.bulk_insert(payments, rows)
