"""The Reserve migration: each person's Investment parent is renamed Reserve, its key unchanged. A parent whose
description the person changed keeps it; the downgrade names the parent back."""

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "a7c9e1f3b5d6"
AFTER = "b8d0f2a4c6e7"
NOW = "2026-01-01 00:00:00"
ANN = "00000000-0000-4000-8000-0000000000aa"
BEA = "00000000-0000-4000-8000-0000000000bb"


@pytest.fixture
def alembic(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    engine = sa.create_engine(url)
    command.upgrade(Config("alembic.ini"), BEFORE)
    with engine.begin() as c:
        c.exec_driver_sql("PRAGMA foreign_keys=OFF")
        for n, (user, details) in enumerate([(ANN, "Your Investment accounts"), (BEA, "Funds and EPF")], start=1):
            c.execute(
                sa.text(
                    "INSERT INTO accounts (id, user_id, name, details, type, system_key, bill_rounding, pinned, "
                    "created, updated) VALUES (:id, :u, 'Investment', :d, 'assets.investment', 'assets.investment', "
                    "'none', 0, :t, :t)"
                ),
                {"id": f"00000000-0000-4000-8000-00000000000{n}", "u": user, "d": details, "t": NOW},
            )
    yield Config("alembic.ini"), engine
    engine.dispose()


def _parents(engine):
    with engine.connect() as c:
        rows = c.execute(sa.text("SELECT user_id, name, details, type FROM accounts ORDER BY user_id")).all()
    return [tuple(r) for r in rows]


def test_the_parent_is_renamed_reserve_and_back(alembic):
    config, engine = alembic
    command.upgrade(config, AFTER)
    assert _parents(engine) == [
        (ANN, "Reserve", "Your Reserve accounts", "assets.investment"),
        (BEA, "Reserve", "Funds and EPF", "assets.investment"),
    ]
    command.downgrade(config, BEFORE)
    assert _parents(engine) == [
        (ANN, "Investment", "Your Investment accounts", "assets.investment"),
        (BEA, "Investment", "Funds and EPF", "assets.investment"),
    ]
