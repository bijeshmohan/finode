"""Merges: where an account, a category or an envelope went when it was merged into another

Revision ID: c93e57d1a08f
Revises: b6d8f0a2c4e1
Create Date: 2026-12-23 22:30:00.000000

One new, empty table. Nothing in the books is touched. Merges made before it are not known, so a change a phone made
before one of those is still refused.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c93e57d1a08f"
down_revision: str | Sequence[str] | None = "b6d8f0a2c4e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "merges",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("auth.users.id"), nullable=False),
        sa.Column("into_id", sa.Uuid(), nullable=False),
    )
    op.create_index("ix_merges_user_id", "merges", ["user_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE merges ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index("ix_merges_user_id", table_name="merges")
    op.drop_table("merges")
