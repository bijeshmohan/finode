"""Migration f3b5d7c9e1a4: the budget becomes a ledger (moves and legs), every book gets Inflow, Unallocated and
Outflow, and no envelope's balance changes. The downgrade puts the old tables back as they were."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "e2a4c6b8d0f3"
AFTER = "f3b5d7c9e1a4"
NOW = datetime.now(UTC)
TYPES = {"date": sa.Date(), "amount": sa.Numeric(24, 8), "created": sa.DateTime(), "updated": sa.DateTime()}


@pytest.fixture
def alembic(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    config = Config("alembic.ini")
    engine = sa.create_engine(url)
    yield config, engine
    engine.dispose()


def _insert(c: sa.Connection, table: str, **values):
    values = {"id": uuid4(), "created": NOW, "updated": NOW, **values}
    columns = (sa.column(k, sa.Uuid() if k == "id" or k.endswith("_id") else TYPES.get(k)) for k in values)
    c.execute(sa.insert(sa.table(table, *columns)).values(**values))
    return values["id"]


def _person(c: sa.Connection) -> dict:
    """A bank, a card and a fund; a salary, a shop paid from two envelopes and partly from none, a card bill, a SIP, a
    refund, and an expense from before any envelope was filled."""
    user = uuid4()
    book = _insert(c, "books", user_id=user, name="My book")
    own = {"user_id": user, "book_id": book}
    ids = {"user": user, "book": book}
    for name, kind in (
        ("Expenses", None),
        ("Income", None),
        ("Bank", "assets.cash"),
        ("Card", "liabilities.cards"),
        ("Fund", "assets.investment"),
    ):
        ids[name] = _insert(c, "accounts", **own, name=name, type=kind)
    for name in ("Food", "Home"):
        ids[name] = _insert(c, "envelopes", user_id=user, name=name, icon="tag")

    def entry(day: date, debit: str, credit: str, amount: str, *parts: tuple[str, str]):
        made = _insert(c, "transactions", **own, date=day)
        for account, side in ((debit, "DEBIT"), (credit, "CREDIT")):
            _insert(
                c, "postings", **own, transaction_id=made, account_id=ids[account], side=side, amount=Decimal(amount)
            )
        for name, part in parts:
            _insert(
                c, "envelope_spends", user_id=user, transaction_id=made, envelope_id=ids[name], amount=Decimal(part)
            )
        return made

    def move(source: str | None, target: str | None, amount: str, note: str | None = None):
        return _insert(
            c,
            "envelope_moves",
            user_id=user,
            date=date(2026, 12, 1),
            from_envelope_id=ids[source] if source else None,
            to_envelope_id=ids[target] if target else None,
            amount=Decimal(amount),
            note=note,
        )

    ids["early"] = entry(date(2026, 11, 1), "Expenses", "Bank", "50")
    ids["salary"] = entry(date(2026, 12, 1), "Bank", "Income", "1000")
    ids["fill"] = move(None, "Food", "300", "payday")
    ids["moved"] = move("Food", "Home", "100")
    ids["back"] = move("Home", None, "10.5")
    ids["shop"] = entry(date(2026, 12, 2), "Expenses", "Card", "120", ("Food", "70"), ("Home", "30"))
    ids["bill"] = entry(date(2026, 12, 3), "Card", "Bank", "120")
    ids["sip"] = entry(date(2026, 12, 4), "Fund", "Bank", "200")
    ids["interest"] = entry(date(2026, 12, 4), "Fund", "Income", "5")
    ids["refund"] = entry(date(2026, 12, 5), "Bank", "Expenses", "20", ("Food", "-15"))
    return ids


def _legs(c: sa.Connection, ids: dict) -> dict[str, dict[str, Decimal]]:
    """Each move by what the test calls it, with its legs by envelope."""
    rows = c.execute(
        sa.text(
            "SELECT m.id, m.transaction_id, e.name, l.amount FROM legs l JOIN moves m ON m.id = l.move_id "
            "JOIN envelopes e ON e.id = l.envelope_id WHERE m.user_id = :u"
        ).bindparams(u=ids["user"].hex)
    ).all()
    called = {v.hex: k for k, v in ids.items()}
    found: dict[str, dict[str, Decimal]] = {}
    for move_id, transaction_id, name, amount in rows:
        found.setdefault(called[transaction_id or move_id], {})[name] = Decimal(str(amount))
    return found


def _old(c: sa.Connection) -> dict[str, list]:
    columns = {
        "envelopes": "id, user_id, name, icon",
        "envelope_moves": "id, user_id, date, from_envelope_id, to_envelope_id, amount, note",
        "envelope_spends": "user_id, transaction_id, envelope_id, amount",
    }
    return {
        table: sorted(map(tuple, c.execute(sa.text(f"SELECT {names} FROM {table}")).all()), key=str)
        for table, names in columns.items()
    }


def test_the_budget_becomes_moves_and_legs_with_the_same_balances(alembic):
    config, engine = alembic
    command.upgrade(config, BEFORE)
    with engine.begin() as c:
        ana, ben = _person(c), _person(c)
        before = _old(c)
    command.upgrade(config, AFTER)
    with engine.connect() as c:
        for ids in (ana, ben):
            legs = _legs(c, ids)
            assert legs == {
                "early": {"Unallocated": Decimal(-50), "Outflow": Decimal(50)},
                "salary": {"Inflow": Decimal(-1000), "Unallocated": Decimal(1000)},
                "fill": {"Unallocated": Decimal(-300), "Food": Decimal(300)},
                "moved": {"Food": Decimal(-100), "Home": Decimal(100)},
                "back": {"Home": Decimal("-10.5"), "Unallocated": Decimal("10.5")},
                "shop": {
                    "Food": Decimal(-70),
                    "Home": Decimal(-30),
                    "Unallocated": Decimal(-20),
                    "Outflow": Decimal(120),
                },
                "sip": {"Unallocated": Decimal(-200), "Outflow": Decimal(200)},
                "refund": {"Inflow": Decimal(-20), "Food": Decimal(15), "Unallocated": Decimal(5)},
            }, "the card's bill and what happened outside the budget move nothing"
        keys = c.execute(sa.text("SELECT book_id, system_key FROM envelopes WHERE system_key IS NOT NULL")).all()
        assert sorted(keys) == sorted(
            (ids["book"].hex, key) for ids in (ana, ben) for key in ("inflow", "unallocated", "outflow")
        )
        assert c.execute(sa.text("SELECT count(*) FROM envelopes WHERE book_id IS NULL")).scalar() == 0
        assert not {"envelope_moves", "envelope_spends"} & set(sa.inspect(c).get_table_names())
        note = c.execute(sa.text("SELECT note, date FROM moves WHERE id = :i").bindparams(i=ana["fill"].hex)).one()
        assert tuple(note) == ("payday", "2026-12-01")

    command.downgrade(config, BEFORE)
    with engine.connect() as c:
        assert _old(c) == before
        assert not {"moves", "legs"} & set(sa.inspect(c).get_table_names())
        assert "book_id" not in {k["name"] for k in sa.inspect(c).get_columns("envelopes")}
    command.upgrade(config, AFTER)  # and up again


def test_a_person_with_envelopes_and_no_book_gets_one(alembic):
    config, engine = alembic
    command.upgrade(config, BEFORE)
    user = uuid4()
    with engine.begin() as c:
        food = _insert(c, "envelopes", user_id=user, name="Food", icon="tag")
        _insert(c, "envelope_moves", user_id=user, date=date(2026, 12, 1), to_envelope_id=food, amount=Decimal(5))
    command.upgrade(config, AFTER)
    with engine.connect() as c:
        names = c.execute(sa.text("SELECT e.name FROM envelopes e JOIN books b ON b.id = e.book_id")).scalars().all()
        assert sorted(names) == ["Food", "Inflow", "Outflow", "Unallocated"]
