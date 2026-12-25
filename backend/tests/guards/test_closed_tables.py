"""On Supabase a new table in `public` is open to anyone with the project's public key until row level security is on.
finode reads its tables only as their owner, so every one of them is closed by the migration that makes it."""

import re
from pathlib import Path

from sqlmodel import SQLModel

VERSIONS = Path(__file__).parents[2] / "migrations" / "versions"
CLOSES = re.compile(r"ALTER TABLE (\w+) ENABLE ROW LEVEL SECURITY")


def test_every_table_has_row_level_security():
    closed = {name for file in VERSIONS.glob("*.py") for name in CLOSES.findall(file.read_text())}
    # The older tables were closed together, from a list.
    [together] = VERSIONS.glob("b7e4d9a1c653_*.py")
    listed = re.search(r"^OPEN = \((.*?)^\)", together.read_text(), re.DOTALL | re.MULTILINE)
    closed |= set(re.findall(r'"(\w+)"', listed.group(1))) if listed else set()
    ours = {table.name for table in SQLModel.metadata.tables.values() if table.schema is None}  # not auth.users
    left_open = sorted(ours - closed)
    assert not left_open, (
        f"{left_open}: add ALTER TABLE … ENABLE ROW LEVEL SECURITY (on postgresql) to the migration that makes the table"
    )
