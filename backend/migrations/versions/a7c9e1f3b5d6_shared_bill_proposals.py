"""shared bills sent to a linked person, as proposals to accept or decline

Revision ID: a7c9e1f3b5d6
Revises: f6b8d0e2a4c5
Create Date: 2026-12-05 11:00:00.000000

`contact_proposals` keeps a shared bill one linked person sent the other: the sender's row, made from their entry,
with what it says in the receiver's terms (the bill, their share, what they paid). Nothing existing changes;
downgrading drops the table.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c9e1f3b5d6"
down_revision: str | Sequence[str] | None = "f6b8d0e2a4c5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "contact_proposals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("link_id", sa.Uuid(), nullable=False),
        sa.Column("to_user_id", sa.Uuid(), nullable=False),
        sa.Column("description", sa.String(length=40), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("total_amount", sa.Numeric(24, 8), nullable=False),
        sa.Column("share", sa.Numeric(24, 8), nullable=False),
        sa.Column("paid", sa.Numeric(24, 8), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"]),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("transaction_id", name="uq_contact_proposals_entry"),
    )
    op.create_index("ix_contact_proposals_user", "contact_proposals", ["user_id"])
    op.create_index("ix_contact_proposals_to", "contact_proposals", ["to_user_id", "status"])
    op.create_index("ix_contact_proposals_link", "contact_proposals", ["link_id"])


def downgrade() -> None:
    op.drop_index("ix_contact_proposals_link", table_name="contact_proposals")
    op.drop_index("ix_contact_proposals_to", table_name="contact_proposals")
    op.drop_index("ix_contact_proposals_user", table_name="contact_proposals")
    op.drop_table("contact_proposals")
