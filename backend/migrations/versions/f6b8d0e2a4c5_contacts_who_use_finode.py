"""contacts who use finode: invites, links and blocks

Revision ID: f6b8d0e2a4c5
Revises: e5a7c9d1f3b4
Create Date: 2026-12-05 09:30:00.000000

`contact_invites` keeps the hash of a one-time invite to link a contact with the person it stands for,
`contact_links` one side of a link (the other side is the peer's row with the same `link_id`), and `contact_blocks`
the people someone unlinked and blocked. Nothing existing changes; downgrading drops the three tables.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f6b8d0e2a4c5"
down_revision: str | Sequence[str] | None = "e5a7c9d1f3b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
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


def downgrade() -> None:
    op.drop_index("ix_contact_blocks_user_id", table_name="contact_blocks")
    op.drop_table("contact_blocks")
    op.drop_index("ix_contact_links_link", table_name="contact_links")
    op.drop_table("contact_links")
    op.drop_index("ix_contact_invites_contact", table_name="contact_invites")
    op.drop_index("ix_contact_invites_user", table_name="contact_invites")
    op.drop_table("contact_invites")
