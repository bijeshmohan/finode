"""An envelope has no icon and no colour: those are a category's

Revision ID: c1e7a9d4f2b8
Revises: e3a5c7d9f1b4
Create Date: 2026-12-23 07:30:00.000000

An envelope that wore an icon looked like a category (the owner's rule, 2026-12-23). `envelopes.icon` and
`envelopes.tint` go. The downgrade brings the columns back with the generic tag on every envelope: which icon and
colour each one had is not kept.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c1e7a9d4f2b8"
down_revision: str | Sequence[str] | None = "e3a5c7d9f1b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Dropped in place, on SQLite too (no batch): nothing else in the table names these columns.
    op.drop_column("envelopes", "tint")
    op.drop_column("envelopes", "icon")


def downgrade() -> None:
    op.add_column("envelopes", sa.Column("icon", sa.String(length=40), nullable=False, server_default="tag"))
    op.add_column("envelopes", sa.Column("tint", sa.String(length=12), nullable=True))
