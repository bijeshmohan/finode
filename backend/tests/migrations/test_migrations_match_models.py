"""The migrations make the database production has; the models are what the app and the schema page
(docs/developer/reference/schema.md) believe it has. Running every migration must give what the models say."""

import re

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlmodel import SQLModel

import finode.models  # noqa: F401  (registers every table)
from finode.config import settings

TABLES = {table.name: table for table in SQLModel.metadata.tables.values() if table.schema is None}  # not auth.users


@pytest.fixture(scope="module")
def migrated(tmp_path_factory):
    url = f"sqlite:///{tmp_path_factory.mktemp('schema') / 'migrated.db'}"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(settings, "database_url", url)
        command.upgrade(Config("alembic.ini"), "head")
    engine = sa.create_engine(url)
    yield sa.inspect(engine)
    engine.dispose()


def _words(sql) -> list[str]:
    """A check's words, whatever their order: a list of values may be written in another one."""
    return sorted(re.findall(r"\w+|[^\w\s]", str(sql)))


def test_the_same_tables(migrated):
    assert set(migrated.get_table_names()) - {"alembic_version"} == set(TABLES)


@pytest.mark.parametrize("name", sorted(TABLES))
def test_a_table_is_what_its_model_says(migrated, name):
    table, dialect = TABLES[name], sa.create_engine("sqlite://").dialect
    assert {
        c["name"]: (c["type"].compile(dialect), c["nullable"], c["default"] is not None)
        for c in migrated.get_columns(name)
    } == {c.name: (c.type.compile(dialect), c.nullable, c.server_default is not None) for c in table.columns}
    assert {(i["name"], tuple(i["column_names"]), bool(i["unique"])) for i in migrated.get_indexes(name)} == {
        (i.name, tuple(c.name for c in i.columns), bool(i.unique)) for i in table.indexes
    }
    assert {tuple(u["column_names"]) for u in migrated.get_unique_constraints(name)} == {
        tuple(c.name for c in u.columns) for u in table.constraints if isinstance(u, sa.UniqueConstraint)
    }
    assert {c["name"]: _words(c["sqltext"]) for c in migrated.get_check_constraints(name)} == {
        c.name: _words(c.sqltext) for c in table.constraints if isinstance(c, sa.CheckConstraint)
    }
    assert {(tuple(k["constrained_columns"]), k["referred_table"]) for k in migrated.get_foreign_keys(name)} - {
        (("user_id",), "users")
    } == {
        (tuple(c.name for c in k.columns), k.referred_table.name)
        for k in table.foreign_key_constraints
        if k.referred_table.schema is None
    }
