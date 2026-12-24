"""Phones download the books again: what was deleted before this may still be on them

Revision ID: e5a7c9d1f3b6
Revises: c93e57d1a08f
Create Date: 2026-12-24 15:45:00.000000

The change feed named deleted rows in a way the phones did not recognise, so an envelope, a tag or anything else that no
total tells of stayed on them. A new epoch for everyone makes each phone empty its copy and download it once more. The
books are not touched. An edit to an entry still waiting on a phone is shown to the person to decide on.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5a7c9d1f3b6"
down_revision: str | Sequence[str] | None = "c93e57d1a08f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    postgres = op.get_bind().dialect.name == "postgresql"
    epoch = "replace(gen_random_uuid()::text, '-', '')" if postgres else "lower(hex(randomblob(16)))"
    op.execute(f"UPDATE sync_states SET epoch = {epoch}")


def downgrade() -> None:
    """Nothing to put back: an epoch only names a run of revisions."""
