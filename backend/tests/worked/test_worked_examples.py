"""shared/examples/worked/*.json: sets of books as the change feed gives them, their backup file, the files they
export, and what every page answers on them. The server is held to them here; the phones work the pages out themselves from the same rows and are held to the same answers.

After a change to a rule or an answer: `make worked-examples`, and read the difference before you commit it."""

import json
import os
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import Column, Date, DateTime, Numeric, TypeDecorator, Uuid
from sqlmodel import SQLModel, select

from finode.models import SYNCED, Book
from finode.repositories.sync import SyncRepository
from tests.conftest import TEST_USER_ID
from tests.data.test_backup import rich  # noqa: F401  (a ledger that uses every feature)
from tests.paths import SHARED

from .books import BOOKS
from .clock import freeze
from .pages import pages

FOLDER = SHARED / "examples" / "worked"


def _text(example: dict) -> str:
    """One row or answer a line: small enough to keep, and a change shows as the lines that changed."""

    def line(value: object) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)

    rows = ",\n".join(
        f'  "{table}": [\n' + ",\n".join(f"   {line(r)}" for r in sorted(found, key=line)) + "\n  ]"
        for table, found in example["rows"].items()
    )
    days = ",\n".join(
        f'  {{"today": "{day["today"]}", "pages": [\n' + ",\n".join(f"   {line(p)}" for p in day["pages"]) + "\n  ]}"
        for day in example["days"]
    )
    backup = ",\n".join(
        f'  "{part}": [\n' + ",\n".join(f"   {line(r)}" for r in held) + "\n  ]"
        if isinstance(held, list) and held
        else f'  "{part}": {line(held)}'
        for part, held in example["backup"].items()
    )
    # Line by line too: joined by line ends, they are the file.
    exports = ",\n".join(
        f'  "{kind}": [\n' + ",\n".join(f"   {line(t)}" for t in text.split("\n")) + "\n  ]"
        for kind, text in example["exports"].items()
    )
    return (
        f'{{\n "about": {line(example["about"])},\n "rows": {{\n{rows}\n }},\n'
        f' "totals": {line(example["totals"])},\n "backup": {{\n{backup}\n }},\n "exports": {{\n{exports}\n }},\n "days": [\n{days}\n ]\n}}\n'
    )


@pytest.fixture
def frozen(monkeypatch, request):
    return freeze(monkeypatch, BOOKS[request.getfixturevalue("name")].written)


@pytest.mark.parametrize("name", BOOKS)
def test_the_server_answers_as_the_examples_say(name, frozen, client, session, request):
    example = BOOKS[name]
    for fixture in example.needs:
        request.getfixturevalue(fixture)
    example.write(client)
    feed = client.get("/api/sync").json()
    assert not feed["more"]
    # A phone does not see revisions in these books: how many a write takes is the database's business.
    rows = {t: [{k: v for k, v in r.items() if k != "revision"} for r in found] for t, found in feed["rows"].items()}

    def read(today: date) -> list[dict]:
        frozen.today = today
        return [{"path": where, "answer": answer} for where, answer in pages(client, today.isoformat())]

    # The rows a phone keeps are enough: books put together from nothing else give the same pages.
    whole = read(example.read[0])
    _start_from(session, feed["rows"])
    differ = [(a, b) for a, b in zip(whole, read(example.read[0]), strict=True) if a != b]
    assert not differ, f"{len(differ)} pages need something the feed does not carry; the first: {differ[0]}"
    days = [{"today": today.isoformat(), "pages": read(today)} for today in example.read]
    # The file a phone writes from the same rows. When it was made is no part of what is in it.
    backup = client.get("/api/backup").json()
    del backup["exported_at"]
    exports = {kind: client.get(f"/api/export?format={kind}").content.decode("utf-8-sig") for kind in ("csv", "ledger")}
    text = _text(
        {
            "about": example.about,
            "rows": rows,
            "totals": feed["totals"],
            "backup": backup,
            "exports": exports,
            "days": days,
        }
    )

    file = FOLDER / f"{name}.json"
    if os.environ.get("FINODE_WRITE_EXAMPLES"):
        file.write_text(text)
    # Line by line: comparing the whole text would take pytest minutes to explain.
    then, now = file.read_text().splitlines(), text.splitlines()
    changed = [(a, b) for a, b in zip(then, now, strict=False) if a != b]
    assert not changed and len(then) == len(now), (
        f"{len(changed)} lines differ (make worked-examples writes them again); the first: {changed[:1]}"
    )


def _start_from(session, rows: dict[str, list[dict]]) -> None:
    """Empty the database and fill it with the feed's rows alone."""
    tables = SQLModel.metadata.tables
    before = SyncRepository(session, TEST_USER_ID).account_totals()
    book = session.exec(select(Book.id)).one()
    kept = {c.name for c in tables["books"].columns}
    made = session.execute(tables["books"].select()).mappings().one()
    connection = session.connection()
    connection.exec_driver_sql("PRAGMA defer_foreign_keys = ON")
    for table in reversed(SQLModel.metadata.sorted_tables):
        if table.schema is None:
            session.execute(table.delete())
    session.execute(tables["books"].insert(), {k: made[k] for k in kept})
    for table in SQLModel.metadata.sorted_tables:
        if table.schema is None and table.name in rows:
            for row in rows[table.name]:
                own = {"user_id": TEST_USER_ID, "book_id": book}
                values = {k: v for k, v in {**row, **own}.items() if k in table.c}
                session.execute(table.insert(), {k: _value(table.c[k], v) for k, v in values.items()})
    session.commit()
    session.expire_all()
    assert set(rows) <= set(SYNCED)
    assert SyncRepository(session, TEST_USER_ID).account_totals() == before


def _value(column: Column, value: Any) -> Any:
    """The JSON's text as the column's own type."""
    if not isinstance(value, str):
        return value
    kind = column.type.impl if isinstance(column.type, TypeDecorator) else column.type
    if isinstance(kind, Uuid):
        return UUID(value)
    if isinstance(kind, Numeric):
        return Decimal(value)
    if isinstance(kind, DateTime):
        return datetime.fromisoformat(value)
    if isinstance(kind, Date):
        return date.fromisoformat(value)
    return value
