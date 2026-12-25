"""Every table is closed to Supabase's public roles

Revision ID: b7e4d9a1c653
Revises: e5a7c9d1f3b6
Create Date: 2026-12-25 11:00:00.000000

finode reads and writes its tables only through its own API, as their owner. Supabase also gives the roles behind its
Data API (`anon`, `authenticated`) every right on whatever is made in `public`, so the older tables stood open to anyone
holding the project's public key. Row level security goes on for those that lacked it (no policy: nobody but the owner
gets a row), and the two roles lose their rights, on these tables and on any made later. The books are not touched.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7e4d9a1c653"
down_revision: str | Sequence[str] | None = "e5a7c9d1f3b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Made before tables were closed as they were created (books, moves, legs, receipts, merges and the change feed were).
OPEN = (
    "accounts",
    "alembic_version",
    "api_tokens",
    "contacts",
    "dealings",
    "envelopes",
    "oauth_grants",
    "obligations",
    "postings",
    "profiles",
    "requests",
    "settlements",
    "shares",
    "splits",
    "tags",
    "transaction_tags",
    "transactions",
)
CLOSED = ("books", "legs", "merges", "moves", "receipts", "sync_changes", "sync_states")
PUBLIC_ROLES = ("anon", "authenticated")


def upgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name != "postgresql":
        return
    for table in OPEN:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    # A Postgres of one's own, without Supabase, has no such roles.
    roles = connection.execute(sa.text("SELECT rolname FROM pg_roles")).scalars().all()
    for role in PUBLIC_ROLES:
        if role in roles:
            op.execute(f"REVOKE ALL ON TABLE {', '.join(OPEN + CLOSED)} FROM {role}")
            op.execute(f"ALTER DEFAULT PRIVILEGES REVOKE ALL ON TABLES FROM {role}")
            op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM {role}")


def downgrade() -> None:
    """Nothing to put back: older code reads the tables as their owner too, and opening them again helps nobody."""
