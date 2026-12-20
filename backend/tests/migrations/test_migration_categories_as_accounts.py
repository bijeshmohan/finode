"""Migration d1f3b5a7c9e2: categories become accounts one level under the Expenses and Income roots, with their ids
(2026-12-19). A line on a root that carried a category moves to the category's account, one with Uncategorised stays on
the root, and a category on a loan's or a fund's line is dropped (that entry is a transfer now). The downgrade makes
the categories again and moves the lines back."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "b9d1f3a5c7e0"
AFTER = "d1f3b5a7c9e2"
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


def _id(name: str, value) -> sa.BindParameter:
    return sa.bindparam(name, value, type_=sa.Uuid())


def _stamp() -> sa.BindParameter:
    return sa.bindparam("t", NOW, type_=sa.DateTime(timezone=True))


def _account(c: sa.Connection, name: str, kind: str | None = None, parent: UUID | None = None) -> UUID:
    account_id = uuid4()
    c.execute(
        sa.text(
            "INSERT INTO accounts (id, user_id, name, parent_id, type, created, updated) "
            "VALUES (:id, :u, :name, :p, :type, :t, :t)"
        ).bindparams(_id("id", account_id), _id("u", USER), _id("p", parent), _stamp(), name=name, type=kind)
    )
    return account_id


def _category(c: sa.Connection, name: str, kind: str, system_key: str | None = None, closed: bool = False) -> UUID:
    category_id = uuid4()
    c.execute(
        sa.text(
            "INSERT INTO budget_categories (id, user_id, name, kind, icon, tint, system_key, closed_on, details, "
            "created, updated) VALUES (:id, :u, :name, :kind, 'utensils', 'rose', :key, :closed, :details, :t, :t)"
        ).bindparams(
            _id("id", category_id),
            _id("u", USER),
            _stamp(),
            sa.bindparam("closed", date(2026, 11, 1) if closed else None, type_=sa.Date()),
            name=name,
            kind=kind,
            key=system_key,
            details=f"{name} note",
        )
    )
    return category_id


def _entry(c: sa.Connection, day: date, *lines: tuple[UUID, str, str, UUID | None]) -> UUID:
    transaction_id = uuid4()
    c.execute(
        sa.text(
            "INSERT INTO transactions (id, user_id, date, created, updated) VALUES (:id, :u, :d, :t, :t)"
        ).bindparams(_id("id", transaction_id), _id("u", USER), _stamp(), sa.bindparam("d", day, type_=sa.Date()))
    )
    for account_id, side, amount, category_id in lines:
        c.execute(
            sa.text(
                "INSERT INTO postings (id, user_id, transaction_id, account_id, side, amount, category_id, created, "
                "updated) VALUES (:id, :u, :x, :a, :side, :amount, :c, :t, :t)"
            ).bindparams(
                _id("id", uuid4()),
                _id("u", USER),
                _id("x", transaction_id),
                _id("a", account_id),
                _id("c", category_id),
                _stamp(),
                sa.bindparam("amount", Decimal(amount), type_=sa.Numeric(24, 8)),
                side=side,
            )
        )
    return transaction_id


def _lines(c: sa.Connection, transaction_id: UUID) -> set[tuple[str, str]]:
    rows = c.execute(
        sa.text("SELECT account_id, side FROM postings WHERE transaction_id = :x").bindparams(_id("x", transaction_id))
    ).all()
    return {(a, s) for a, s in rows}


def test_categories_become_accounts_under_their_roots_and_the_lines_follow(alembic):
    config, engine = alembic
    command.upgrade(config, BEFORE)
    with engine.begin() as c:
        expenses, income = _account(c, "Expenses"), _account(c, "Income")
        bank = _account(c, "HDFC", "assets.cash")
        loan = _account(c, "Home", "liabilities.loan")
        food = _category(c, "Food", "spending")
        _category(c, "Old", "spending", closed=True)
        salary = _category(c, "Salary", "earning")
        emi = _category(c, "EMI", "spending")
        waiting = _category(c, "Uncategorised", "spending", "uncategorised.spending")
        shop = _entry(c, date(2026, 10, 5), (expenses, "DEBIT", "40", food), (bank, "CREDIT", "40", None))
        pay = _entry(c, date(2026, 10, 1), (bank, "DEBIT", "900", None), (income, "CREDIT", "900", salary))
        paid_emi = _entry(c, date(2026, 10, 2), (loan, "DEBIT", "100", emi), (bank, "CREDIT", "100", None))
        later = _entry(c, date(2026, 10, 3), (expenses, "DEBIT", "5", waiting), (bank, "CREDIT", "5", None))
    command.upgrade(config, AFTER)
    with engine.connect() as c:
        made = {
            r[1]: r
            for r in c.execute(
                sa.text(
                    "SELECT id, name, parent_id, icon, tint, details, closed_on, type FROM accounts "
                    "WHERE parent_id IN (:e, :i)"
                ).bindparams(_id("e", expenses), _id("i", income))
            ).all()
        }
        assert set(made) == {"Food", "Old", "Salary", "EMI"}, "every category but the built-in one, an account"
        assert made["Food"][:6] == (food.hex, "Food", expenses.hex, "utensils", "rose", "Food note"), "same id"
        assert made["Salary"][2] == income.hex and made["Old"][6] is not None and made["Food"][7] is None
        assert _lines(c, shop) == {(food.hex, "DEBIT"), (bank.hex, "CREDIT")}
        assert _lines(c, pay) == {(bank.hex, "DEBIT"), (salary.hex, "CREDIT")}
        assert _lines(c, paid_emi) == {(loan.hex, "DEBIT"), (bank.hex, "CREDIT")}, "a transfer now"
        assert _lines(c, later) == {(expenses.hex, "DEBIT"), (bank.hex, "CREDIT")}, "it waits on the root"
        tables = set(sa.inspect(c).get_table_names())
        assert "budget_categories" not in tables
        assert "category_id" not in {col["name"] for col in sa.inspect(c).get_columns("postings")}

    command.downgrade(config, BEFORE)
    with engine.connect() as c:
        rows = c.execute(
            sa.text(
                "SELECT account_id, category_id FROM postings WHERE transaction_id = :x AND side = 'DEBIT'"
            ).bindparams(_id("x", shop))
        ).one()
        assert rows == (expenses.hex, food.hex), "back on the root, with its category"
        kinds = dict(c.execute(sa.text("SELECT name, kind FROM budget_categories")).all())
        assert kinds["Food"] == "spending" and kinds["Salary"] == "earning"
        assert "Uncategorised" in kinds, "a line on the root takes the built-in one again"
        assert c.execute(sa.text("SELECT count(*) FROM accounts WHERE name = 'Food'")).scalar() == 0
    command.upgrade(config, AFTER)  # and up again
