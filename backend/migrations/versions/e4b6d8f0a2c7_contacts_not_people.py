"""the parents of contacts' accounts say contacts, not people

Revision ID: e4b6d8f0a2c7
Revises: d2f4a6c8e0b1
Create Date: 2026-12-27 17:30:00.000000

People is called Contacts everywhere. The tables and columns already were (`contacts`, `accounts.contact_id`); what was
left is the description finode writes on the Contacts it keeps under each type. No balance, name or id changes.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e4b6d8f0a2c7"
down_revision: str | Sequence[str] | None = "d2f4a6c8e0b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DETAILS = (
    ("What people owe you", "What your contacts owe you"),
    ("What you owe people", "What you owe your contacts"),
)


def _say(old: str, new: str) -> None:
    accounts = sa.table("accounts", sa.column("details", sa.String), sa.column("system_key", sa.String))
    op.execute(
        accounts.update().where(accounts.c.system_key.like("%.contacts"), accounts.c.details == old).values(details=new)
    )


def upgrade() -> None:
    for old, new in DETAILS:
        _say(old, new)


def downgrade() -> None:
    for old, new in DETAILS:
        _say(new, old)
