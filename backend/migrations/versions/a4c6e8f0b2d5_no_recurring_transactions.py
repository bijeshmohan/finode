"""No recurring transactions

Revision ID: a4c6e8f0b2d5
Revises: f3b5d7c9e1a4
Create Date: 2026-12-22 12:00:00.000000

Recurring transactions leave finode for the first release (the owner's choice, 2026-12-22): `recurring_transactions` and
`recurring_postings` go, with the link an entry had to the rule that recorded it (`transactions.recurring_id`,
`recurring_date`). Every entry a rule recorded stays as it is, an ordinary entry, and no balance changes.

The rules themselves are deleted for good: take a backup first. The downgrade makes the empty tables again.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a4c6e8f0b2d5"
down_revision: str | Sequence[str] | None = "f3b5d7c9e1a4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("uq_transactions_recurring", table_name="transactions")
    op.drop_index("ix_transactions_recurring_id", table_name="transactions")
    with op.batch_alter_table("transactions") as batch:
        batch.drop_constraint("fk_transactions_recurring", type_="foreignkey")
        batch.drop_column("recurring_date")
        batch.drop_column("recurring_id")
    op.drop_table("recurring_postings")
    op.drop_table("recurring_transactions")


def _stamps() -> list[sa.Column]:
    return [sa.Column(name, sa.DateTime(timezone=True), nullable=False) for name in ("created", "updated")]


def downgrade() -> None:
    op.create_table(
        "recurring_transactions",
        *_stamps(),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("from_account_id", sa.Uuid(), nullable=True),
        sa.Column("to_account_id", sa.Uuid(), nullable=True),
        sa.Column("amount", sa.Numeric(24, 8), nullable=True),
        sa.Column("payee", sa.String(length=40), nullable=True),
        sa.Column("comment", sa.String(length=200), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("frequency", sa.String(length=10), nullable=False),
        sa.Column("every", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("next_date", sa.Date(), nullable=False),
        sa.Column("last_date", sa.Date(), nullable=True),
        sa.Column("skipped_date", sa.Date(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("last_error", sa.String(length=300), nullable=True),
        sa.CheckConstraint("frequency IN ('daily', 'weekly', 'monthly', 'yearly')", name="ck_recurring_frequency"),
        sa.CheckConstraint("every >= 1", name="ck_recurring_every"),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"], name="recurring_transactions_user_fkey"),
        sa.ForeignKeyConstraint(["from_account_id"], ["accounts.id"], name="recurring_transactions_from_account_fkey"),
        sa.ForeignKeyConstraint(["to_account_id"], ["accounts.id"], name="recurring_transactions_to_account_fkey"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recurring_transactions_user_id", "recurring_transactions", ["user_id"])
    op.create_table(
        "recurring_postings",
        *_stamps(),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("recurring_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("side", sa.String(length=6), nullable=False),
        sa.Column("amount", sa.Numeric(24, 8), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint("side IN ('debit', 'credit')", name="ck_recurring_postings_side"),
        sa.CheckConstraint("amount > 0", name="ck_recurring_postings_amount"),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"], name="recurring_postings_user_fkey"),
        sa.ForeignKeyConstraint(["recurring_id"], ["recurring_transactions.id"], name="recurring_postings_rid_fkey"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="recurring_postings_account_fkey"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recurring_postings_user_id", "recurring_postings", ["user_id"])
    op.create_index("ix_recurring_postings_recurring_id", "recurring_postings", ["recurring_id"])
    with op.batch_alter_table("transactions") as batch:
        batch.add_column(sa.Column("recurring_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("recurring_date", sa.Date(), nullable=True))
        batch.create_foreign_key("fk_transactions_recurring", "recurring_transactions", ["recurring_id"], ["id"])
        batch.create_index("ix_transactions_recurring_id", ["recurring_id"])
        batch.create_index("uq_transactions_recurring", ["recurring_id", "recurring_date"], unique=True)
