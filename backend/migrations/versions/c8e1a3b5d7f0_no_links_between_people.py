"""No links between people who use finode

Revision ID: c8e1a3b5d7f0
Revises: b5d7f9a1c3e6
Create Date: 2026-12-22 18:00:00.000000

Linking a contact with the person themselves on finode, and the shared bills sent over a link, are put off for the
first release (the owner's choice, 2026-12-22): `contact_proposals`, `contact_blocks`, `contact_links` and
`contact_invites` go. Contacts, and every entry recorded by accepting a bill, stay as they are, and no balance changes.

The links, blocks and unanswered bills are deleted for good: take a backup first. The downgrade makes the empty tables
again.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c8e1a3b5d7f0"
down_revision: str | Sequence[str] | None = "b5d7f9a1c3e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("contact_proposals")
    op.drop_table("contact_blocks")
    op.drop_table("contact_links")
    op.drop_table("contact_invites")


def downgrade() -> None:
    op.create_table(
        "contact_invites",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("declined_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_contact_invites_token"),
    )
    op.create_index("ix_contact_invites_user", "contact_invites", ["user_id"])
    op.create_index("ix_contact_invites_contact", "contact_invites", ["contact_id"])
    op.create_table(
        "contact_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=False),
        sa.Column("link_id", sa.Uuid(), nullable=False),
        sa.Column("peer_user_id", sa.Uuid(), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("contact_id", name="uq_contact_links_contact"),
        sa.UniqueConstraint("user_id", "peer_user_id", name="uq_contact_links_pair"),
    )
    op.create_index("ix_contact_links_link", "contact_links", ["link_id"])
    op.create_table(
        "contact_blocks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("blocked_user_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=True),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "blocked_user_id", name="uq_contact_blocks_pair"),
    )
    op.create_index("ix_contact_blocks_user_id", "contact_blocks", ["user_id"])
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
