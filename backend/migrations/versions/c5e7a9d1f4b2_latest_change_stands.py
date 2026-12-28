"""Edits: when the person last changed or deleted an entry, so that the latest of two changes stands

Revision ID: c5e7a9d1f4b2
Revises: d2f4a6c8e0b1
Create Date: 2026-12-28 02:30:00.000000

One new, empty table. Nothing in the books is touched. When an entry was changed before this is not known, so a phone's
change to it stands; one deleted before this stays deleted.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5e7a9d1f4b2"
down_revision: str | Sequence[str] | None = "d2f4a6c8e0b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "edits",
        sa.Column("transaction_id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("auth.users.id"), nullable=False),
        sa.Column("made", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_edits_user_id", "edits", ["user_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE edits ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index("ix_edits_user_id", table_name="edits")
    op.drop_table("edits")
