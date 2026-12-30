"""Every table is either kept by the phones (models/sync_triggers.py) or left out for a reason, and a real database gets
the same triggers as the tests' (conftest checks after every test that the feed missed nothing)."""

import importlib.util
from pathlib import Path

from sqlmodel import SQLModel

import finode
from finode.models import SYNCED, sync_triggers

# Not kept on a phone, and why.
NOT_SYNCED = {
    "auth.users": "Supabase's own",
    "books": "one each, named nowhere",
    "requests": "the server's memory of what it was already sent",
    "receipts": "the server's memory of what phones sent it",
    "edits": "how the server tells which of two changes to an entry is the later",
    "merges": "what the server needs to read a phone's older changes",
    "api_tokens": "assistants are managed on the web",
    "oauth_grants": "assistants are managed on the web",
    "locks": "who has two-step sign-in on: the server's own check, asked for at /api/auth/two-step",
    "sync_states": "the feed itself",
    "sync_changes": "the feed itself",
}
# The latest migration that installs the triggers.
MIGRATION = "f4a6c8e0b2d7_change_feed.py"


def test_every_table_is_synced_or_left_out_for_a_reason():
    assert set(SQLModel.metadata.tables) == set(SYNCED) | set(NOT_SYNCED)
    assert not set(SYNCED) & set(NOT_SYNCED)


def test_the_keys_are_the_primary_keys():
    for name, key in SYNCED.items():
        assert {c.name for c in SQLModel.metadata.tables[name].primary_key} == set(key)


def test_the_migration_installs_the_same_triggers_as_the_models():
    path = Path(finode.__file__).parents[1] / "migrations" / "versions" / MIGRATION
    spec = importlib.util.spec_from_file_location("change_feed", path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    assert migration.SYNCED == SYNCED
    assert migration.POSTGRES_FUNCTION == sync_triggers.POSTGRES_FUNCTION
    for table, key in SYNCED.items():
        assert migration._postgres(table, key) == sync_triggers._postgres(table, key)
        assert migration._sqlite(table, key) == sync_triggers._sqlite(table, key)
