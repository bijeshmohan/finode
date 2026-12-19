"""Migration a8c0e2f4b6d9: the monthly plan becomes envelope fills on the 1st, and comes back on a downgrade."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "f7a9c1e3b5d8"
AFTER = "a8c0e2f4b6d9"
USER = uuid4()
NOW = datetime.now(UTC)


@pytest.fixture
def alembic(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    config = Config("alembic.ini")
    engine = sa.create_engine(url)
    yield config, engine
    engine.dispose()


def _category(c: sa.Connection, name: str):
    category_id = uuid4()
    c.execute(
        sa.text(
            "INSERT INTO budget_categories (id, user_id, name, kind, icon, created, updated) "
            "VALUES (:id, :u, :name, 'spending', 'tag', :t, :t)"
        ).bindparams(
            sa.bindparam("id", category_id, type_=sa.Uuid()),
            sa.bindparam("u", USER, type_=sa.Uuid()),
            sa.bindparam("t", NOW, type_=sa.DateTime(timezone=True)),
            name=name,
        )
    )
    return category_id


def _plan(c: sa.Connection, category_id, month: date, amount: str) -> None:
    c.execute(
        sa.text(
            "INSERT INTO budget_allocations (id, user_id, month, category_id, amount, created, updated) "
            "VALUES (:id, :u, :m, :c, :a, :t, :t)"
        ).bindparams(
            sa.bindparam("id", uuid4(), type_=sa.Uuid()),
            sa.bindparam("u", USER, type_=sa.Uuid()),
            sa.bindparam("c", category_id, type_=sa.Uuid()),
            sa.bindparam("m", month, type_=sa.Date()),
            sa.bindparam("a", Decimal(amount), type_=sa.Numeric(24, 8)),
            sa.bindparam("t", NOW, type_=sa.DateTime(timezone=True)),
        )
    )


def _moves(c: sa.Connection) -> list[tuple]:
    rows = c.execute(
        sa.text("SELECT date, from_category_id, to_category_id, amount, note FROM envelope_moves ORDER BY date, amount")
    ).all()
    return [(str(d), f, t, Decimal(str(a)), n) for d, f, t, a, n in rows]


def test_each_months_plan_becomes_a_fill_or_a_take_back_and_comes_back(alembic):
    config, engine = alembic
    command.upgrade(config, BEFORE)
    with engine.begin() as c:
        food, rent = _category(c, "Food"), _category(c, "Rent")
        _plan(c, food, date(2026, 10, 1), "300")
        _plan(c, food, date(2026, 11, 1), "-50")
        _plan(c, rent, date(2026, 11, 1), "0")
    command.upgrade(config, AFTER)
    with engine.connect() as c:
        assert "budget_allocations" not in sa.inspect(c).get_table_names()
        moves = _moves(c)
    f = food.hex
    assert moves == [
        ("2026-10-01", None, f, Decimal(300), "From the monthly budget"),
        ("2026-11-01", f, None, Decimal(50), "From the monthly budget"),
    ], "a positive month is a fill, a negative one a take-back; nothing for a zero"

    with engine.begin() as c:  # a move of the person's own stays a move on the way back
        c.execute(
            sa.text(
                "INSERT INTO envelope_moves (id, user_id, date, to_category_id, amount, created, updated) "
                "VALUES (:id, :u, '2026-12-05', :c, 20, :t, :t)"
            ).bindparams(
                sa.bindparam("id", uuid4(), type_=sa.Uuid()),
                sa.bindparam("u", USER, type_=sa.Uuid()),
                sa.bindparam("c", rent, type_=sa.Uuid()),
                sa.bindparam("t", NOW, type_=sa.DateTime(timezone=True)),
            )
        )
    command.downgrade(config, BEFORE)
    with engine.connect() as c:
        plan = c.execute(sa.text("SELECT month, category_id, amount FROM budget_allocations ORDER BY month")).all()
        assert [(str(m), cat, Decimal(str(a))) for m, cat, a in plan] == [
            ("2026-10-01", f, Decimal(300)),
            ("2026-11-01", f, Decimal(-50)),
        ]
        assert [m[2] for m in _moves(c)] == [rent.hex]
