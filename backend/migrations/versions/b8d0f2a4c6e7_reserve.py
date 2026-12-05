"""Investment is called Reserve

Revision ID: b8d0f2a4c6e7
Revises: a7c9e1f3b5d6
Create Date: 2026-12-05 12:10:00.000000

The type outside the budget that holds money set aside (a fund, shares, a deposit, EPF) is called Reserve (the owner's
choice, 2026-12-05). Its key stays `assets.investment`, so accounts, saved orders and backups are unchanged; only each
person's parent account is renamed (`Assets:Investment` becomes `Assets:Reserve`), and only while it still has the old
name and description finode gave it. The downgrade names it back.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b8d0f2a4c6e7"
down_revision: str | Sequence[str] | None = "a7c9e1f3b5d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _rename(old: str, new: str) -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE accounts SET name = :new, details = CASE WHEN details = :old_details THEN :new_details "
            "ELSE details END WHERE system_key = 'assets.investment' AND name = :old"
        ),
        {"old": old, "new": new, "old_details": f"Your {old} accounts", "new_details": f"Your {new} accounts"},
    )


def upgrade() -> None:
    _rename("Investment", "Reserve")


def downgrade() -> None:
    _rename("Reserve", "Investment")
