"""Migration e3a5c7d9f1b4: a shared bill's payments and category go; the entry's own lines already say both. The
downgrade works them out again from the books, a bill a friend paid part of included."""

from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings
from finode.models.contact import Share, Split

BEFORE = "d2f4b6c8e0a3"
AFTER = "e3a5c7d9f1b4"


def test_payments_and_the_category_go_and_come_back_from_the_books(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, BEFORE)
    engine = sa.create_engine(url)
    now, day = datetime.now(UTC), date(2026, 12, 1)
    user, book, asha, ravi = (uuid4() for _ in range(4))
    expenses, food, bank, card, hers, his, owed_to_her = (uuid4() for _ in range(7))

    def insert(c: sa.Connection, table: str, **values):
        values = {"id": uuid4(), "user_id": user, "created": now} | values
        columns = (sa.column(k, sa.Uuid() if k == "id" or k.endswith("_id") else None) for k in values)
        c.execute(sa.insert(sa.table(table, *columns)).values(**values))
        return values["id"]

    def bill(c: sa.Connection, category, lines, shares, owed, paid):
        entry = insert(c, "transactions", book_id=book, updated=now, date=day, payee="Dinner")
        for account, side, amount in lines:
            insert(
                c,
                "postings",
                updated=now,
                book_id=book,
                transaction_id=entry,
                account_id=account,
                side=side,
                amount=amount,
            )
        split = insert(
            c,
            "splits",
            updated=now,
            transaction_id=entry,
            description="Dinner",
            date=day,
            total_amount=sum(s for _, s in shares),
            category_id=category,
            split_method="equal",
            status="confirmed",
        )
        for contact, amount in shares:
            insert(c, "shares", split_id=split, contact_id=contact, is_self=contact is None, share_amount=amount)
        for contact, direction, amount in owed:
            insert(
                c,
                "obligations",
                contact_id=contact,
                source_transaction_id=entry,
                source_type="shared_expense",
                direction=direction,
                original_amount=amount,
            )
        for contact, account, amount in paid:
            insert(
                c,
                "payments",
                split_id=split,
                contact_id=contact,
                account_id=account,
                is_self=contact is None,
                amount=amount,
            )

    with engine.begin() as c:
        for id_, name, parent, contact in (
            (expenses, "Expenses", None, None),
            (food, "Food", expenses, None),
            (bank, "Bank", None, None),
            (card, "Card", None, None),
            (hers, "Asha", None, asha),
            (his, "Ravi", None, ravi),
            (owed_to_her, "Asha (credit)", None, asha),
        ):
            insert(
                c,
                "accounts",
                id=id_,
                book_id=book,
                updated=now,
                name=name,
                parent_id=parent,
                contact_id=contact,
                type={hers: "assets.cash", his: "assets.cash", owed_to_her: "liabilities.cards"}.get(id_),
            )
        # Paid by the owner from two accounts; then one Asha paid most of.
        bill(
            c,
            food,
            [
                (food, "DEBIT", 100),
                (bank, "CREDIT", 200),
                (card, "CREDIT", 100),
                (hers, "DEBIT", 100),
                (his, "DEBIT", 100),
            ],
            [(None, 100), (asha, 100), (ravi, 100)],
            [(asha, "receivable", 100), (ravi, "receivable", 100)],
            [(None, bank, 200), (None, card, 100)],
        )
        bill(
            c,
            None,
            [(expenses, "DEBIT", 100), (bank, "CREDIT", 50), (owed_to_her, "CREDIT", 150), (his, "DEBIT", 100)],
            [(None, 100), (asha, 100), (ravi, 100)],
            [(asha, "payable", 150), (ravi, "receivable", 100)],
            [(None, bank, 50), (asha, None, 250)],
        )

    def rows(statement: str) -> list:
        with engine.connect() as c:
            return sorted(map(tuple, c.execute(sa.text(statement)).all()), key=str)

    paid = rows("SELECT split_id, contact_id, account_id, is_self, amount FROM payments")
    kept = rows("SELECT id, transaction_id, description, total_amount, split_method, status FROM splits")
    categories = rows("SELECT id, category_id FROM splits")
    assert len(paid) == 4

    command.upgrade(config, AFTER)
    inspector = sa.inspect(engine)
    assert "payments" not in inspector.get_table_names()
    assert rows("SELECT id, transaction_id, description, total_amount, split_method, status FROM splits") == kept
    for model in (Split, Share):
        table = sa.inspect(model).local_table
        assert {c["name"] for c in inspector.get_columns(table.name)} == {c.name for c in table.columns}
        assert {i["name"] for i in inspector.get_indexes(table.name) if not i.get("duplicates_constraint")} == {
            i.name for i in table.indexes
        }
        for kind, found in (
            (sa.CheckConstraint, inspector.get_check_constraints(table.name)),
            (sa.UniqueConstraint, inspector.get_unique_constraints(table.name)),
        ):
            assert {k["name"] for k in found} == {k.name for k in table.constraints if isinstance(k, kind)}
    with engine.begin() as c, pytest.raises(sa.exc.IntegrityError):
        c.execute(sa.text("UPDATE splits SET total_amount = 0"))

    command.downgrade(config, BEFORE)
    assert rows("SELECT split_id, contact_id, account_id, is_self, amount FROM payments") == paid
    assert rows("SELECT id, category_id FROM splits") == categories
    engine.dispose()
