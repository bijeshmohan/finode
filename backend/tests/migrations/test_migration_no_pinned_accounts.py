"""Migration d2f4a6c8e0b1: accounts lose their pin and keep everything else; the downgrade brings it back, off."""

from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "b7e4d9a1c653"
AFTER = "d2f4a6c8e0b1"


def test_the_pin_goes_and_the_account_stays(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, BEFORE)
    engine = sa.create_engine(url)
    own = {"created": datetime.now(UTC), "updated": datetime.now(UTC)}
    user, book = uuid4(), uuid4()

    def insert(c: sa.Connection, table: str, **values):
        columns = (sa.column(k, sa.Uuid() if k == "id" or k.endswith("_id") else None) for k in values)
        c.execute(sa.insert(sa.table(table, *columns)).values(**values))

    with engine.begin() as c:
        insert(c, "books", id=book, user_id=user, name="My book", **own)
        root = {"id": uuid4(), "user_id": user, "book_id": book, "name": "Assets", "details": "what I own"}
        insert(c, "accounts", **root, bill_rounding="none", pinned=True, **own)

    command.upgrade(config, AFTER)
    assert "pinned" not in {c["name"] for c in sa.inspect(engine).get_columns("accounts")}
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT name, details FROM accounts")).all() == [("Assets", "what I own")]

    command.downgrade(config, BEFORE)
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT name, pinned FROM accounts")).all() == [("Assets", 0)]
