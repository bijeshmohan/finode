"""Migration f4a6c8e0b2d7: every row a phone keeps is listed once in the change feed, each with a revision of its own per
person, and the triggers record what is written from then on. The books are not touched, and the downgrade leaves
nothing behind."""

import sqlalchemy as sa
from alembic import command

from finode.models import SYNCED

from .test_migration_budget_ledger import BEFORE as BEFORE_LEDGER
from .test_migration_budget_ledger import _legs, _person, alembic  # noqa: F401 (a fixture)

BEFORE = "d8f2a6c4e1b3"
AFTER = "f4a6c8e0b2d7"


def _listed(c: sa.Connection) -> set[tuple[str, str]]:
    return {(t, k) for t, k in c.execute(sa.text("SELECT table_name, row_key FROM sync_changes WHERE NOT deleted"))}


def _rows(c: sa.Connection) -> set[tuple[str, str]]:
    return {
        (table, key)
        for table, parts in SYNCED.items()
        for key in c.execute(sa.text(f"SELECT {" || '\\:' || ".join(parts)} FROM {table}")).scalars()
    }


def _triggers(c: sa.Connection) -> int:
    return c.execute(
        sa.text("SELECT count(*) FROM sqlite_master WHERE type = 'trigger' AND name LIKE 'sync_%'")
    ).scalar_one()


def test_every_row_is_listed_and_later_changes_are_recorded(alembic):
    config, engine = alembic
    command.upgrade(config, BEFORE_LEDGER)
    with engine.begin() as c:
        ana, ben = _person(c), _person(c)
    command.upgrade(config, BEFORE)
    with engine.connect() as c:
        before = _legs(c, ana)
    command.upgrade(config, AFTER)
    with engine.connect() as c:
        assert _legs(c, ana) == before and _legs(c, ben) == before
        assert _listed(c) == _rows(c) != set()
        assert c.execute(sa.text("SELECT count(DISTINCT epoch) FROM sync_states")).scalar_one() == 2
        # Each person's revisions run from 1 without a gap.
        for count, first, last, distinct in c.execute(
            sa.text(
                "SELECT count(*), min(revision), max(revision), count(DISTINCT revision) FROM sync_changes GROUP BY user_id"
            )
        ):
            assert (first, last, distinct) == (1, count, count)
        assert _triggers(c) == 3 * len(SYNCED)

    with engine.begin() as c:
        gone = c.execute(sa.text("SELECT id FROM legs LIMIT 1")).scalar_one()
        c.execute(sa.text("DELETE FROM legs WHERE id = :id"), {"id": gone})
    with engine.connect() as c:
        change = c.execute(
            sa.text(
                "SELECT deleted, revision = (SELECT max(revision) FROM sync_changes WHERE user_id = s.user_id) "
                "FROM sync_changes s WHERE row_key = :id"
            ),
            {"id": gone},
        ).one()
        assert tuple(change) == (1, 1), "the latest change is that the leg went"

    command.downgrade(config, BEFORE)
    with engine.connect() as c:
        assert _triggers(c) == 0
        assert not {"sync_states", "sync_changes"} & set(sa.inspect(c).get_table_names())
    command.upgrade(config, AFTER)  # and up again
    with engine.connect() as c:
        assert _listed(c) == _rows(c)
