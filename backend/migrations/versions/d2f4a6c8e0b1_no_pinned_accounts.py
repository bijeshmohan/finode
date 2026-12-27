"""accounts can no longer be pinned (put off for the first release)

Revision ID: d2f4a6c8e0b1
Revises: b7e4d9a1c653
Create Date: 2026-12-27 08:00:00.000000

`accounts.pinned` only listed an account a second time at the top of the Accounts page: no balance, budget or entry
depended on it. Which accounts were pinned is forgotten: a downgrade brings the column back with nothing pinned. The
sync feed goes on sending `pinned: false`, which the iPhone app from before cannot read an account without.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d2f4a6c8e0b1"
down_revision: str | Sequence[str] | None = "b7e4d9a1c653"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("accounts") as batch:
        batch.drop_column("pinned")


def downgrade() -> None:
    op.add_column("accounts", sa.Column("pinned", sa.Boolean(), nullable=False, server_default=sa.false()))
