"""Migration e5a7c9d1f3b6: everyone gets a new epoch of their own, and nothing else changes."""

import sqlalchemy as sa
from alembic import command

from .test_migration_budget_ledger import BEFORE as BEFORE_LEDGER
from .test_migration_budget_ledger import _legs, _person, alembic  # noqa: F401 (a fixture)

BEFORE = "c93e57d1a08f"
AFTER = "e5a7c9d1f3b6"


def _epochs(c: sa.Connection) -> dict[str, str]:
    return {row.user_id: row.epoch for row in c.execute(sa.text("SELECT user_id, epoch FROM sync_states"))}


def _changes(c: sa.Connection) -> list[tuple]:
    return sorted(tuple(r) for r in c.execute(sa.text("SELECT * FROM sync_changes")))


def test_every_phone_starts_again(alembic):
    config, engine = alembic
    command.upgrade(config, BEFORE_LEDGER)
    with engine.begin() as c:
        ana = _person(c)
        _person(c)
    command.upgrade(config, BEFORE)
    with engine.connect() as c:
        epochs, changes, legs = _epochs(c), _changes(c), _legs(c, ana)
    command.upgrade(config, AFTER)
    with engine.connect() as c:
        after = _epochs(c)
        assert after.keys() == epochs.keys() and len(epochs) == 2
        assert len({*after.values(), *epochs.values()}) == 4, "a new one each, and none alike"
        assert _changes(c) == changes and _legs(c, ana) == legs
    command.downgrade(config, BEFORE)
