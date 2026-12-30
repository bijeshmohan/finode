"""Locks: who has two-step sign-in on

Revision ID: d6f8a0b2c4e7
Revises: c5e7a9d1f4b2
Create Date: 2026-12-30 03:00:00.000000

One new, empty table: nobody has two-step sign-in yet. Nothing in the books is touched.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d6f8a0b2c4e7"
down_revision: str | Sequence[str] | None = "c5e7a9d1f4b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "locks",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("auth.users.id"), primary_key=True),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE locks ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("locks")
