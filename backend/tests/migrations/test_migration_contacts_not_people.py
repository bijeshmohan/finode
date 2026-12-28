"""Migration e4b6d8f0a2c7: the Contacts finode keeps under a type say contacts, not people; nothing else changes."""

from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "d2f4a6c8e0b1"
AFTER = "e4b6d8f0a2c7"


def test_only_finodes_own_description_is_said_anew(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, BEFORE)
    engine = sa.create_engine(url)
    now, user, book = datetime.now(UTC), uuid4(), uuid4()

    def insert(c: sa.Connection, table: str, **values) -> None:
        columns = (sa.column(k, sa.Uuid() if k == "id" or k.endswith("_id") else None) for k in values)
        c.execute(sa.insert(sa.table(table, *columns)).values(**values))

    accounts = {
        "owed": ("assets.cash.contacts", "What people owe you"),
        "owing": ("liabilities.cards.contacts", "What you owe people"),
        "own words": (None, "What people owe you"),
    }
    with engine.begin() as c:
        insert(c, "books", id=book, user_id=user, name="Personal", created=now, updated=now)
        for name, (key, details) in accounts.items():
            insert(
                c,
                "accounts",
                id=uuid4(),
                user_id=user,
                book_id=book,
                name=name,
                details=details,
                system_key=key,
                bill_rounding="none",
                created=now,
                updated=now,
            )

    def details() -> dict[str, str]:
        with engine.connect() as c:
            return dict(c.execute(sa.text("SELECT name, details FROM accounts")).tuples().all())

    before = details()
    command.upgrade(config, AFTER)
    assert details() == {
        "owed": "What your contacts owe you",
        "owing": "What you owe your contacts",
        "own words": "What people owe you",
    }
    command.downgrade(config, BEFORE)
    assert details() == before
