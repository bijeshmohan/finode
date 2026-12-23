"""The triggers that record every change to a synced table in `sync_changes` (docs/developer/reference/sync.md).

A writer locks the person's `sync_states` row until its transaction ends, and only then takes the next revision, so two
writers to one person's books finish in the order of their revisions: a phone that has read revision 7 can never miss a
6 that commits later. The row is locked, never rewritten: a long import that updated it at every statement would leave
thousands of dead copies for each next statement to step over.

Postgres runs one trigger per statement: rows written together share a revision.
SQLite (development and tests) has only triggers per row; the feed reads the same either way.

A migration carries its own copy of what it installs. To sync another table, add it here and write a migration that
installs its triggers and lists its rows (tests/guards/test_sync_coverage.py)."""

from sqlalchemy import Connection, MetaData, event, text
from sqlmodel import SQLModel

# Every table a phone keeps, with its primary key.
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
            f"CREATE TRIGGER {name} AFTER {action.upper()} ON {table} BEGIN "  # noqa: S608  # our own table names
            f"INSERT INTO sync_states (user_id, epoch) VALUES ({row}.user_id, lower(hex(randomblob(16)))) "
            "ON CONFLICT (user_id) DO NOTHING; "
            "INSERT INTO sync_changes (user_id, table_name, row_key, revision, deleted) "
            f"SELECT {row}.user_id, '{table}', {row_key}, coalesce(max(revision), 0) + 1, {deleted} "
            f"FROM sync_changes WHERE user_id = {row}.user_id "
            "ON CONFLICT (user_id, table_name, row_key) "
            "DO UPDATE SET revision = excluded.revision, deleted = excluded.deleted; END"
        )
    return found


def statements(dialect: str, tables: dict[str, tuple[str, ...]] | None = None) -> list[str]:
    """What installs the triggers on `tables` (all the synced ones by default); running it again changes nothing."""
    each = _postgres if dialect == "postgresql" else _sqlite
    found = [POSTGRES_FUNCTION] if dialect == "postgresql" else []
    for table, key in (tables or SYNCED).items():
        found.extend(each(table, key))
    return found


def install(connection: Connection) -> None:
    for statement in statements(connection.dialect.name):
        connection.execute(text(statement.replace(":", "\\:")))


@event.listens_for(SQLModel.metadata, "after_create")
def _with_the_tables(metadata: MetaData, connection: Connection, **_: object) -> None:
    """A database made from the models (the tests) has the triggers too; everywhere else a migration brings them."""
    install(connection)
