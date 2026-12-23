"""Migration d8f2a6c4e1b3: every book gets Credit Dues, which holds what is owed on Credit accounts, and no other
envelope's balance changes. The downgrade puts the moves back as they were."""

from decimal import Decimal

import sqlalchemy as sa
from alembic import command

from .test_migration_budget_ledger import BEFORE as BEFORE_LEDGER
from .test_migration_budget_ledger import _legs, _person, alembic  # noqa: F401 (a fixture)

BEFORE = "c1e7a9d4f2b8"
AFTER = "d8f2a6c4e1b3"


def _balances(legs: dict[str, dict[str, Decimal]]) -> dict[str, Decimal]:
    held: dict[str, Decimal] = {}
    for amounts in legs.values():
        for name, amount in amounts.items():
            held[name] = held.get(name, Decimal(0)) + amount
    return held


def test_credit_dues_holds_what_is_owed_and_the_other_balances_stay(alembic):
    config, engine = alembic
    command.upgrade(config, BEFORE_LEDGER)
    with engine.begin() as c:
        ana, ben = _person(c), _person(c)
    command.upgrade(config, BEFORE)
    with engine.connect() as c:
        before = _legs(c, ana)
    command.upgrade(config, AFTER)
    with engine.connect() as c:
        after = _legs(c, ana)
        assert _legs(c, ben) == after
    assert after["shop"] == {"Food": Decimal(-70), "Home": Decimal(-30), "Unallocated": -20, "Credit Dues": 120}
    assert after["bill"] == {"Credit Dues": Decimal(-120), "Outflow": Decimal(120)}, "it had no move"
    assert {k: v for k, v in after.items() if k not in ("shop", "bill")} == {
        k: v for k, v in before.items() if k != "shop"
    }
    old, new = _balances(before), _balances(after)
    assert new.pop("Credit Dues") == 0, "the bill was paid"
    assert new == old

    command.downgrade(config, BEFORE)
    with engine.connect() as c:
        assert _legs(c, ana) == before and _legs(c, ben) == before
        assert not c.execute(sa.text("SELECT 1 FROM envelopes WHERE system_key = 'credit'")).all()
    command.upgrade(config, AFTER)  # and up again
    with engine.connect() as c:
        assert _legs(c, ana) == after
