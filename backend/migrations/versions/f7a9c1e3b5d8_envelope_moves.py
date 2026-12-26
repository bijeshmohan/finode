"""envelope moves: dated fills and moves of envelopes

Revision ID: f7a9c1e3b5d8
Revises: e4a6c8b0d2f5
Create Date: 2026-12-17 16:00:00.000000

Classic envelopes (docs/developer/reference/budget.md, the owner's choice 2026-12-17): money is put into an envelope (a
spending category) on a day, moved between two, or taken back to Unallocated. Only the new table: the monthly plan
(`budget_allocations`) stays until the apps move to envelopes, and is read as fills on the 1st of each month until then.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f7a9c1e3b5d8"
down_revision: str | Sequence[str] | None = "e4a6c8b0d2f5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "envelope_moves",
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("from_category_id", sa.Uuid(), nullable=True),
        sa.Column("to_category_id", sa.Uuid(), nullable=True),
        sa.Column("amount", sa.Numeric(24, 8), nullable=False),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.CheckConstraint("amount > 0", name="ck_envelope_moves_positive"),
        sa.CheckConstraint(
            "from_category_id IS NOT NULL OR to_category_id IS NOT NULL", name="ck_envelope_moves_one_side"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint(["from_category_id"], ["budget_categories.id"]),
        sa.ForeignKeyConstraint(["to_category_id"], ["budget_categories.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_envelope_moves_user_id"), "envelope_moves", ["user_id"], unique=False)
    op.create_index(op.f("ix_envelope_moves_date"), "envelope_moves", ["date"], unique=False)
    op.create_index(op.f("ix_envelope_moves_from_category_id"), "envelope_moves", ["from_category_id"], unique=False)
    op.create_index(op.f("ix_envelope_moves_to_category_id"), "envelope_moves", ["to_category_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_envelope_moves_to_category_id"), table_name="envelope_moves")
    op.drop_index(op.f("ix_envelope_moves_from_category_id"), table_name="envelope_moves")
    op.drop_index(op.f("ix_envelope_moves_date"), table_name="envelope_moves")
    op.drop_index(op.f("ix_envelope_moves_user_id"), table_name="envelope_moves")
    op.drop_table("envelope_moves")
