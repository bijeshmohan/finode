"""The migration that brings old tag names into the rule of 2026-12-14 (letters, digits and hyphens, a letter first):
renamed, merged with a tag that already has the new name, and recurring rules follow."""

import json

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "d2f4a6c8e0b3"
AFTER = "e4a6c8b0d2f5"
USER = "00000000-0000-0000-0000-000000000001"


@pytest.fixture
def alembic(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    engine = sa.create_engine(url)
    yield Config("alembic.ini"), engine
    engine.dispose()


def test_old_names_are_renamed_or_merged(alembic):
    config, engine = alembic
    command.upgrade(config, BEFORE)
    with engine.begin() as c:
        for tag_id, name in [
            ("t1", "office_lunch"),
            ("t2", "office-lunch"),
            ("t3", "2025-diwali"),
            ("t4", "work"),
            ("t5", "goa__trip"),
        ]:
            c.execute(
                sa.text(
                    "INSERT INTO tags (id, user_id, name, created, updated) "
                    "VALUES (:id, :user, :name, '2026-01-01', '2026-01-01')"
                ),
                {"id": tag_id, "user": USER, "name": name},
            )
        for transaction_id, tag_id in [("e1", "t1"), ("e1", "t2"), ("e2", "t1"), ("e3", "t3")]:
            c.execute(
                sa.text("INSERT INTO transaction_tags (transaction_id, tag_id, user_id) VALUES (:e, :t, :u)"),
                {"e": transaction_id, "t": tag_id, "u": USER},
            )
    with engine.begin() as c:
        rule = c.execute(sa.text("SELECT * FROM recurring_transactions")).first()
        assert rule is None
    command.upgrade(config, AFTER)
    with engine.connect() as c:
        names = dict(c.execute(sa.text("SELECT id, name FROM tags")).all())
        assert names == {"t2": "office-lunch", "t3": "diwali", "t4": "work", "t5": "goa-trip"}
        links = sorted(c.execute(sa.text("SELECT transaction_id, tag_id FROM transaction_tags")).all())
        assert links == [("e1", "t2"), ("e2", "t2"), ("e3", "t3")], "merged into office-lunch, once each"


def test_recurring_rules_follow(alembic):
    config, engine = alembic
    command.upgrade(config, BEFORE)
    columns = {c["name"] for c in sa.inspect(engine).get_columns("recurring_transactions")}
    with engine.begin() as c:
        values = {
            "id": "r1",
            "user_id": USER,
            "created": "2026-01-01",
            "updated": "2026-01-01",
            "frequency": "monthly",
            "every": 1,
            "start_date": "2026-01-01",
            "next_date": "2026-01-01",
            "active": 1,
            "tags": json.dumps(["office_lunch", "work", "1-work"]),
        }
        values = {k: v for k, v in values.items() if k in columns}
        c.execute(
            sa.text(
                f"INSERT INTO recurring_transactions ({', '.join(values)}) VALUES ({', '.join(':' + k for k in values)})"
            ),
            values,
        )
    command.upgrade(config, AFTER)
    with engine.connect() as c:
        assert json.loads(c.execute(sa.text("SELECT tags FROM recurring_transactions")).scalar_one()) == [
            "office-lunch",
            "work",
        ]
