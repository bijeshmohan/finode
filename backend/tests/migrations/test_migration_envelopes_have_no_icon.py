"""Migration c1e7a9d4f2b8: an envelope loses its icon and its colour and keeps everything else; the downgrade brings the
columns back with the generic tag."""

from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "e3a5c7d9f1b4"
AFTER = "c1e7a9d4f2b8"


def test_icon_and_colour_go_and_the_envelope_stays(tmp_path, monkeypatch):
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
        food = {"id": uuid4(), "user_id": user, "book_id": book, "name": "Food", "details": "the weekly shop"}
        insert(c, "envelopes", **food, icon="utensils", tint="rose", **own)

    command.upgrade(config, AFTER)
    assert not {"icon", "tint"} & {c["name"] for c in sa.inspect(engine).get_columns("envelopes")}
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT name, details FROM envelopes")).all() == [("Food", "the weekly shop")]

    command.downgrade(config, BEFORE)
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT name, icon, tint FROM envelopes")).all() == [("Food", "tag", None)]
