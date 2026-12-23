"""Receipts: the changes phones have sent, each made once

Revision ID: b6d8f0a2c4e1
Revises: f4a6c8e0b2d7
Create Date: 2026-12-23 18:00:00.000000

One new, empty table. Nothing in the books is touched.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b6d8f0a2c4e1"
down_revision: str | Sequence[str] | None = "f4a6c8e0b2d7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "receipts",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("auth.users.id"), primary_key=True),
        sa.Column("key", sa.String(length=100), primary_key=True),
        sa.Column("revision", sa.BigInteger(), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE receipts ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("receipts")
