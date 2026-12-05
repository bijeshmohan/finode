"""The Investment and Loan migration: the type column takes the two new keys and a saved order of the types gets them
at its end. The downgrade takes them out again, and refuses while an account has one of them."""

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

USER = "00000000-0000-4000-8000-0000000000aa"
BEFORE = "c3e5a7b9d1f2"
AFTER = "d4f6b8c0e2a3"
NOW = "2026-01-01 00:00:00"


@pytest.fixture
def alembic(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    engine = sa.create_engine(url)
    command.upgrade(Config("alembic.ini"), BEFORE)
    with engine.begin() as c:
        c.execute(
            sa.text(
                "INSERT INTO profiles (user_id, currency, account_type_order, created, updated) "
                "VALUES (:u, 'INR', 'liabilities.cards,assets.cash', :t, :t)"
            ),
            {"u": USER, "t": NOW},
        )
    yield Config("alembic.ini"), engine
    engine.dispose()


def _order(engine):
    with engine.connect() as c:
        return c.execute(sa.text("SELECT account_type_order FROM profiles")).scalar()


def _add(engine, type_):
    with engine.begin() as c:
        c.exec_driver_sql("PRAGMA foreign_keys=OFF")
        c.execute(
            sa.text(
                "INSERT INTO accounts (id, user_id, name, type, bill_rounding, pinned, created, updated) "
                "VALUES ('00000000-0000-4000-8000-000000000001', :u, 'Fund', :k, 'none', 0, :t, :t)"
            ),
            {"u": USER, "k": type_, "t": NOW},
        )


def test_a_saved_order_gets_the_new_types_at_its_end(alembic):
    config, engine = alembic
    command.upgrade(config, AFTER)
    assert _order(engine) == "liabilities.cards,assets.cash,assets.investment,liabilities.loan"
    command.downgrade(config, BEFORE)
    assert _order(engine) == "liabilities.cards,assets.cash"


def test_the_type_column_takes_the_new_keys_only_after_it(alembic):
    config, engine = alembic
    with pytest.raises(sa.exc.IntegrityError):
        _add(engine, "assets.investment")
    command.upgrade(config, AFTER)
    _add(engine, "assets.investment")


def test_the_downgrade_refuses_while_an_investment_exists(alembic):
    config, engine = alembic
    command.upgrade(config, AFTER)
    _add(engine, "assets.investment")
    with pytest.raises(RuntimeError, match="Investment or Loan"):
        command.downgrade(config, BEFORE)
