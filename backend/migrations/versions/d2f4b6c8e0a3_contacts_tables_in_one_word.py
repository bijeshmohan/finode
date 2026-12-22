"""The Contacts tables get one-word names

Revision ID: d2f4b6c8e0a3
Revises: c8e1a3b5d7f0
Create Date: 2026-12-22 20:00:00.000000

`party_transactions` is `dealings`, `party_obligations` is `obligations`, `obligation_settlements` is `settlements`,
`contact_requests` is `requests`, `shared_expenses` is `splits`, `expense_shares` is `shares` and
`expense_contributions` is `payments` (the owner's choice, 2026-12-22). A column that names one of them follows:
`shared_expense_id` is `split_id`; so do the names of constraints and indexes.

Only names change: every row stays as it is. Postgres renames in place; SQLite cannot rename a constraint, so there each
table is made again under its new name and its rows are copied. It can be undone.
"""

import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d2f4b6c8e0a3"
down_revision: str | Sequence[str] | None = "c8e1a3b5d7f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# A table comes after the ones it points at.
TABLES = {
    "party_transactions": "dealings",
    "party_obligations": "obligations",
    "obligation_settlements": "settlements",
    "contact_requests": "requests",
    "shared_expenses": "splits",
    "expense_shares": "shares",
    "expense_contributions": "payments",
}
# By the old name of the table that has the column.
COLUMNS = {
    "expense_shares": ("shared_expense_id", "split_id"),
    "expense_contributions": ("shared_expense_id", "split_id"),
}
# Indexes named for more than their table.
INDEXES = {
    "ix_expense_shares_expense": "ix_shares_split",
    "ix_expense_contributions_expense": "ix_payments_split",
}


def _flip(pairs: dict[str, str]) -> dict[str, str]:
    return {new: old for old, new in pairs.items()}


def _new_name(name: str, tables: dict[str, str], columns: dict[str, tuple[str, str]], indexes: dict[str, str]) -> str:
    """What a constraint or an index is called once its table (and the column in its name) is renamed."""
    if name in indexes:
        return indexes[name]
    for old, new in tables.items():
        if found := re.fullmatch(rf"((?:ck|uq|ix|fk)_)?{old}_(.+)", name):
            rest = found[2]
            if old in columns:
                rest = re.sub(rf"^{columns[old][0]}(?=_)", columns[old][1], rest)
            return f"{found[1] or ''}{new}_{rest}"
    return name


def _rename_postgres(tables: dict[str, str], columns: dict[str, tuple[str, str]], indexes: dict[str, str]) -> None:
    bind = op.get_bind()
    constraints = sa.text("SELECT conname FROM pg_constraint WHERE conrelid = to_regclass(:name) ORDER BY conname")
    # An index behind a constraint is renamed with it.
    others = sa.text(
        "SELECT c.relname FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid WHERE i.indrelid = to_regclass(:name) "
        "AND NOT EXISTS (SELECT 1 FROM pg_constraint k WHERE k.conindid = i.indexrelid AND k.conrelid = i.indrelid) "
        "ORDER BY c.relname"
    )
    for old, new in tables.items():
        for name in bind.scalars(constraints, {"name": old}).all():
            if (called := _new_name(name, tables, columns, indexes)) != name:
                op.execute(sa.text(f'ALTER TABLE {old} RENAME CONSTRAINT "{name}" TO "{called}"'))
        for name in bind.scalars(others, {"name": old}).all():
            if (called := _new_name(name, tables, columns, indexes)) != name:
                op.execute(sa.text(f'ALTER INDEX "{name}" RENAME TO "{called}"'))
        if old in columns:
            before, after = columns[old]
            op.execute(sa.text(f"ALTER TABLE {old} RENAME COLUMN {before} TO {after}"))
        op.rename_table(old, new)


def _rename_sqlite(tables: dict[str, str], columns: dict[str, tuple[str, str]], indexes: dict[str, str]) -> None:
    bind = op.get_bind()
    made = sa.text("SELECT type, name, sql FROM sqlite_master WHERE tbl_name = :name AND sql IS NOT NULL")

    def rewritten(sql: str, table: str) -> str:
        for old, new in tables.items():
            sql = re.sub(rf'((?:CREATE TABLE|REFERENCES|\bON)\s+"?){old}(?=["\s(])', rf"\g<1>{new}", sql)
        if table in columns:
            sql = re.sub(rf"\b{columns[table][0]}\b", columns[table][1], sql)
        return re.sub(r"\b(?:ck|uq|ix|fk)_\w+", lambda m: _new_name(m[0], tables, columns, indexes), sql)

    for old, new in tables.items():
        parts = bind.execute(made, {"name": old}).all()
        table = next(part for part in parts if part.type == "table")
        kept = [c["name"] for c in sa.inspect(bind).get_columns(old)]
        before, after = columns.get(old, ("", ""))
        op.execute(sa.text(rewritten(table.sql, old).replace(":", r"\:")))
        op.execute(
            sa.text(
                f"INSERT INTO {new} ({', '.join(after if c == before else c for c in kept)}) "
                f"SELECT {', '.join(kept)} FROM {old}"
            )
        )
        for index in (part for part in parts if part.type == "index"):
            op.drop_index(index.name, table_name=old)
            op.execute(sa.text(rewritten(index.sql, old)))
    for old in reversed(tables):
        op.drop_table(old)


def _rename(tables: dict[str, str], columns: dict[str, tuple[str, str]], indexes: dict[str, str]) -> None:
    if op.get_bind().dialect.name == "postgresql":
        _rename_postgres(tables, columns, indexes)
    else:
        _rename_sqlite(tables, columns, indexes)


def upgrade() -> None:
    _rename(TABLES, COLUMNS, INDEXES)


def downgrade() -> None:
    _rename(_flip(TABLES), {TABLES[t]: (new, old) for t, (old, new) in COLUMNS.items()}, _flip(INDEXES))
