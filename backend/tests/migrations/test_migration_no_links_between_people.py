"""Migration c8e1a3b5d7f0: the tables of links between people who use finode go, and the contact stays. The downgrade
makes them again, empty."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "b5d7f9a1c3e6"
AFTER = "c8e1a3b5d7f0"
TABLES = {"contact_invites", "contact_links", "contact_blocks", "contact_proposals"}


def test_the_link_tables_go_and_the_contact_stays(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, BEFORE)
    engine = sa.create_engine(url)
    now, user, contact = datetime.now(UTC), uuid4(), uuid4()

    def insert(c: sa.Connection, table: str, **values) -> None:
        columns = (sa.column(k, sa.Uuid() if k == "id" or k.endswith("_id") else None) for k in values)
        c.execute(sa.insert(sa.table(table, *columns)).values(**values))

    with engine.begin() as c:
        insert(c, "contacts", id=contact, user_id=user, name="Asha", created=now, updated=now)
        insert(
            c,
            "contact_invites",
            id=uuid4(),
            user_id=user,
            contact_id=contact,
            token_hash="x" * 64,
            created=now,
            expires_at=now + timedelta(days=7),
        )
        insert(
            c,
            "contact_links",
            id=uuid4(),
            user_id=user,
            contact_id=contact,
            link_id=uuid4(),
            peer_user_id=uuid4(),
            created=now,
        )

    command.upgrade(config, AFTER)
    assert not TABLES & set(sa.inspect(engine).get_table_names())
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT name FROM contacts")).scalars().all() == ["Asha"]

    command.downgrade(config, BEFORE)
    assert set(sa.inspect(engine).get_table_names()) >= TABLES
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT count(*) FROM contact_links")).scalar() == 0
    engine.dispose()
