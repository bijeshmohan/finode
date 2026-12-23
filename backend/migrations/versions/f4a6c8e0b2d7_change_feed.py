"""The change feed: a revision per person, and the revision that last changed each row a phone keeps

Revision ID: f4a6c8e0b2d7
Revises: d8f2a6c4e1b3
Create Date: 2026-12-23 12:00:00.000000

Two tables (sync_states, sync_changes) and the triggers that fill them. Every row already in the books is listed once,
so a phone's first download is the feed read from the start. Nothing in the books is touched.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f4a6c8e0b2d7"
down_revision: str | Sequence[str] | None = "d8f2a6c4e1b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# What finode/models/sync_triggers.py installed on this day.
SYNCED: dict[str, tuple[str, ...]] = {
    "profiles": ("user_id",),
    "contacts": ("id",),
    "accounts": ("id",),
    "envelopes": ("id",),
    "tags": ("id",),
    "transactions": ("id",),
    "postings": ("id",),
    "transaction_tags": ("transaction_id", "tag_id"),
    "moves": ("id",),
    "legs": ("id",),
    "dealings": ("id",),
    "obligations": ("id",),
    "settlements": ("id",),
    "splits": ("id",),
    "shares": ("id",),
}

POSTGRES_FUNCTION = """
CREATE OR REPLACE FUNCTION sync_record() RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
DECLARE
    owner uuid;
    next_revision bigint;
BEGIN
    FOR owner IN SELECT DISTINCT user_id FROM changed ORDER BY user_id LOOP
        INSERT INTO sync_states (user_id, epoch)
            VALUES (owner, replace(gen_random_uuid()::text, '-', '')) ON CONFLICT (user_id) DO NOTHING;
        PERFORM 1 FROM sync_states WHERE user_id = owner FOR UPDATE;
        SELECT coalesce(max(revision), 0) + 1 INTO next_revision FROM sync_changes WHERE user_id = owner;
        INSERT INTO sync_changes (user_id, table_name, row_key, revision, deleted)
            SELECT owner, TG_TABLE_NAME, k.row_key, next_revision, TG_OP = 'DELETE'
            FROM changed AS r
            CROSS JOIN LATERAL (
                SELECT string_agg(replace(to_jsonb(r) ->> part, '-', ''), ':' ORDER BY place) AS row_key
                FROM unnest(TG_ARGV) WITH ORDINALITY AS key(part, place)
            ) AS k
            WHERE r.user_id = owner
            ON CONFLICT (user_id, table_name, row_key)
                DO UPDATE SET revision = excluded.revision, deleted = excluded.deleted;
    END LOOP;
    RETURN NULL;
END $$
"""


def _postgres(table: str, key: tuple[str, ...]) -> list[str]:
    arguments = ", ".join(f"'{part}'" for part in key)
    found = []
    for action, rows in (("insert", "NEW"), ("update", "NEW"), ("delete", "OLD")):
        name = f"sync_{table}_{action}"
        found.append(f"DROP TRIGGER IF EXISTS {name} ON {table}")
        found.append(
            f"CREATE TRIGGER {name} AFTER {action.upper()} ON {table} REFERENCING {rows} TABLE AS changed "
            f"FOR EACH STATEMENT EXECUTE FUNCTION sync_record({arguments})"
        )
    return found


def _sqlite(table: str, key: tuple[str, ...]) -> list[str]:
    found = []
    for action, row in (("insert", "NEW"), ("update", "NEW"), ("delete", "OLD")):
        name, deleted = f"sync_{table}_{action}", int(action == "delete")
        row_key = " || ':' || ".join(f"{row}.{part}" for part in key)
        found.append(f"DROP TRIGGER IF EXISTS {name}")
        found.append(
            f"CREATE TRIGGER {name} AFTER {action.upper()} ON {table} BEGIN "
            f"INSERT INTO sync_states (user_id, epoch) VALUES ({row}.user_id, lower(hex(randomblob(16)))) "
            "ON CONFLICT (user_id) DO NOTHING; "
            "INSERT INTO sync_changes (user_id, table_name, row_key, revision, deleted) "
            f"SELECT {row}.user_id, '{table}', {row_key}, coalesce(max(revision), 0) + 1, {deleted} "
            f"FROM sync_changes WHERE user_id = {row}.user_id "
            "ON CONFLICT (user_id, table_name, row_key) "
            "DO UPDATE SET revision = excluded.revision, deleted = excluded.deleted; END"
        )
    return found


def _run(statement: str) -> None:
    op.execute(sa.text(statement.replace(":", "\\:")))


def upgrade() -> None:
    postgres = op.get_bind().dialect.name == "postgresql"
    op.create_table(
        "sync_states",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("auth.users.id"), primary_key=True),
        sa.Column("epoch", sa.String(length=32), nullable=False),
    )
    op.create_table(
        "sync_changes",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("auth.users.id"), primary_key=True),
        sa.Column("table_name", sa.String(length=30), primary_key=True),
        sa.Column("row_key", sa.String(length=65), primary_key=True),
        sa.Column("revision", sa.BigInteger(), nullable=False),
        sa.Column("deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    hexed = "replace(CAST({} AS text), '-', '')" if postgres else "{}"
    rows = " UNION ALL ".join(
        f"SELECT user_id, {place} AS place, '{table}' AS table_name, "  # our own table names
        f"{" || ':' || ".join(hexed.format(part) for part in key)} AS row_key FROM {table}"
        for place, (table, key) in enumerate(SYNCED.items())
    )
    # Each row a revision of its own, so the first download is cut into pages like any other.
    _run(
        "INSERT INTO sync_changes (user_id, table_name, row_key, revision, deleted) "  # as above
        "SELECT user_id, table_name, row_key, row_number() OVER (PARTITION BY user_id ORDER BY place, row_key), false "
        f"FROM ({rows}) AS every_row"
    )
    epoch = "replace(CAST(gen_random_uuid() AS text), '-', '')" if postgres else "lower(hex(randomblob(16)))"
    _run(
        "INSERT INTO sync_states (user_id, epoch) "  # as above
        f"SELECT user_id, {epoch} FROM (SELECT DISTINCT user_id FROM sync_changes) AS everyone"
    )
    op.create_index("ix_sync_changes_user_revision", "sync_changes", ["user_id", "revision"])
    if postgres:
        op.execute("ALTER TABLE sync_states ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE sync_changes ENABLE ROW LEVEL SECURITY")
        _run(POSTGRES_FUNCTION)
    for table, key in SYNCED.items():
        for statement in (_postgres if postgres else _sqlite)(table, key):
            _run(statement)


def downgrade() -> None:
    postgres = op.get_bind().dialect.name == "postgresql"
    for table in SYNCED:
        for action in ("insert", "update", "delete"):
            op.execute(f"DROP TRIGGER IF EXISTS sync_{table}_{action}" + (f" ON {table}" if postgres else ""))
    if postgres:
        op.execute("DROP FUNCTION IF EXISTS sync_record()")
    op.drop_table("sync_changes")
    op.drop_table("sync_states")
