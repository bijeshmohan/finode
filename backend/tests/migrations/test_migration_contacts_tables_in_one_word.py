"""Migration d2f4b6c8e0a3: the Contacts tables get one-word names. Every row, constraint and index is there under the new
name, and the downgrade gives the old ones back as they were."""

from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings
from finode.models.contact import Dealing, Obligation, Request, Settlement, Share

BEFORE = "c8e1a3b5d7f0"
AFTER = "d2f4b6c8e0a3"
TABLES = {
    "party_transactions": "dealings",
    "party_obligations": "obligations",
    "obligation_settlements": "settlements",
    "contact_requests": "requests",
    "shared_expenses": "splits",
    "expense_shares": "shares",
    "expense_contributions": "payments",
}


def _rows(engine: sa.Engine, tables) -> list:
    with engine.connect() as c:
        return [c.execute(sa.text(f"SELECT * FROM {table} ORDER BY id")).all() for table in tables]


def _made(engine: sa.Engine) -> list:
    with engine.connect() as c:
        return c.execute(
            sa.text(
                "SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE '_alembic%' ORDER BY name"
            )
        ).all()


def test_the_contacts_tables_keep_every_row_under_their_new_names(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, BEFORE)
    engine = sa.create_engine(url)
    now, day = datetime.now(UTC), date(2026, 12, 1)
    user, contact, entry, paid, account, debt, bill = (uuid4() for _ in range(7))

    def insert(c: sa.Connection, table: str, **values) -> None:
        values = {"id": uuid4(), "user_id": user, "created": now} | values
        columns = (sa.column(k, sa.Uuid() if k == "id" or k.endswith("_id") else None) for k in values)
        c.execute(sa.insert(sa.table(table, *columns)).values(**values))

    with engine.begin() as c:
        insert(c, "party_transactions", contact_id=contact, transaction_id=entry, purpose="expense", direction="sent")
        insert(
            c,
            "party_obligations",
            id=debt,
            contact_id=contact,
            source_transaction_id=entry,
            source_type="shared_expense",
            direction="receivable",
            original_amount=60,
        )
        insert(c, "obligation_settlements", obligation_id=debt, settlement_transaction_id=paid, amount=25)
        insert(c, "contact_requests", key="k1", transaction_id=paid)
        insert(
            c,
            "shared_expenses",
            id=bill,
            updated=now,
            transaction_id=entry,
            description="Dinner",
            date=day,
            total_amount=100,
            split_method="shares",
            status="confirmed",
        )
        insert(c, "expense_shares", shared_expense_id=bill, is_self=True, share_amount=40, share_value=2)
        insert(
            c,
            "expense_shares",
            shared_expense_id=bill,
            contact_id=contact,
            is_self=False,
            share_amount=60,
            share_value=3,
        )
        insert(c, "expense_contributions", shared_expense_id=bill, is_self=True, account_id=account, amount=100)
    rows, made = _rows(engine, TABLES), _made(engine)

    command.upgrade(config, AFTER)
    names = set(sa.inspect(engine).get_table_names())
    assert names >= set(TABLES.values()) and not names & set(TABLES)
    assert _rows(engine, TABLES.values()) == rows
    inspector = sa.inspect(engine)
    for model in (Dealing, Obligation, Settlement, Request, Share):  # `splits` and `payments` have changed since
        table = sa.inspect(model).local_table
        assert {c["name"] for c in inspector.get_columns(table.name)} == {c.name for c in table.columns}
        named = {i["name"] for i in inspector.get_indexes(table.name) if not i.get("duplicates_constraint")}
        assert named == {i.name for i in table.indexes}
        for kind, found in (
            (sa.CheckConstraint, inspector.get_check_constraints(table.name)),
            (sa.UniqueConstraint, inspector.get_unique_constraints(table.name)),
        ):
            assert {k["name"] for k in found} == {k.name for k in table.constraints if isinstance(k, kind)}
    with engine.begin() as c, pytest.raises(sa.exc.IntegrityError):
        insert(c, "shares", split_id=bill, is_self=True, share_amount=1)

    command.downgrade(config, BEFORE)
    assert _rows(engine, TABLES) == rows
    assert _made(engine) == made
    engine.dispose()
