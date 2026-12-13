"""a colour a person picks for a category

Revision ID: d2f4a6c8e0b3
Revises: c0e2a4b6d8f1
Create Date: 2026-12-13 06:00:00.000000

`budget_categories.tint` is one of the eight tile tints (finode/category_icons.TINTS) the person chose for the
category, or null for the colour its icon takes. Existing categories keep their icon's colour.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d2f4a6c8e0b3"
down_revision: str | Sequence[str] | None = "c0e2a4b6d8f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("budget_categories") as batch:
        batch.add_column(sa.Column("tint", sa.String(length=12), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("budget_categories") as batch:
        batch.drop_column("tint")
