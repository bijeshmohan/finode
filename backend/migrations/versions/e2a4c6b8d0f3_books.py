"""Books

Revision ID: e2a4c6b8d0f3
Revises: d1f3b5a7c9e2
Create Date: 2026-12-22 08:00:00.000000

The ledger gets its fourth table (the owner's rule, 2026-12-22): a book holds accounts and transactions, and a posting
is in the book of its entry and its account. Everyone who has recorded anything gets one book and everything they have
goes in it; `uq_books_user` keeps it to one each for now. The database then refuses an account under a parent from
another book, a line on an account from another book, and anything in somebody else's book.

A root's name and a type's parent are unique per book instead of per person. No amount, account or entry changes. It
refuses to run, changing nothing, if a line's or a parent's owner is not the owner of what it points at.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e2a4c6b8d0f3"
down_revision: str | Sequence[str] | None = "d1f3b5a7c9e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BOOK_NAME = "My book"
LEDGER = ("accounts", "transactions", "postings")

books = sa.table(
    "books",
    sa.column("created", sa.DateTime(timezone=True)),
    sa.column("updated", sa.DateTime(timezone=True)),
    sa.column("id", sa.Uuid()),
    sa.column("user_id", sa.Uuid()),
    sa.column("name", sa.String()),
)
tables = {
    name: sa.table(
        name,
        *(sa.column(c, sa.Uuid()) for c in ("id", "user_id", "book_id", "parent_id", "transaction_id", "account_id")),
    )
    for name in LEDGER
}


def _check_owners(conn: sa.Connection) -> None:
    for child, column, target in (
        ("accounts", "parent_id", "accounts"),
        ("postings", "transaction_id", "transactions"),
        ("postings", "account_id", "accounts"),
    ):
        row, other = tables[child], tables[target].alias("other")
        wrong = conn.execute(
            sa.select(sa.func.count())
            .select_from(row.join(other, other.c.id == row.c[column]))
            .where(other.c.user_id != row.c.user_id)
        ).scalar_one()
        if wrong:
            raise RuntimeError(f"{wrong} {child} point at another person's {target} ({column}); nothing was changed")


def _swap_unique(old: str, new: str, owner: str, column: str, where: str) -> None:
    op.drop_index(old, table_name="accounts")
    op.create_index(
        new, "accounts", [owner, column], unique=True, sqlite_where=sa.text(where), postgresql_where=sa.text(where)
    )


def upgrade() -> None:
    conn = op.get_bind()
    _check_owners(conn)
    op.create_table(
        "books",
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "user_id", name="uq_books_id_user"),
    )
    op.create_index("uq_books_user", "books", ["user_id"], unique=True)
    if conn.dialect.name == "postgresql":
        # Supabase's data API can reach every table in `public`; finode never uses it, and connects as the table's owner,
        # which this does not hold back.
        op.execute("ALTER TABLE books ENABLE ROW LEVEL SECURITY")

    people = conn.execute(sa.union(*(sa.select(tables[name].c.user_id) for name in LEDGER))).scalars().all()
    now = datetime.now(UTC)
    if people:
        conn.execute(
            sa.insert(books),
            [{"created": now, "updated": now, "id": uuid4(), "user_id": u, "name": BOOK_NAME} for u in people],
        )
    for name in LEDGER:
        op.add_column(name, sa.Column("book_id", sa.Uuid(), nullable=True))
        table = tables[name]
        conn.execute(
            sa.update(table).values(
                book_id=sa.select(books.c.id).where(books.c.user_id == table.c.user_id).scalar_subquery()
            )
        )

    with op.batch_alter_table("accounts") as batch:
        batch.alter_column("book_id", existing_type=sa.Uuid(), nullable=False)
        batch.create_unique_constraint("uq_accounts_id_book", ["id", "book_id"])
        batch.create_foreign_key("fk_accounts_book", "books", ["book_id", "user_id"], ["id", "user_id"])
    # apart from the rest: it points at the unique key made just above
    with op.batch_alter_table("accounts") as batch:
        batch.create_foreign_key("fk_accounts_parent_book", "accounts", ["parent_id", "book_id"], ["id", "book_id"])
    with op.batch_alter_table("transactions") as batch:
        batch.alter_column("book_id", existing_type=sa.Uuid(), nullable=False)
        batch.create_unique_constraint("uq_transactions_id_book", ["id", "book_id"])
        batch.create_foreign_key("fk_transactions_book", "books", ["book_id", "user_id"], ["id", "user_id"])
    with op.batch_alter_table("postings") as batch:
        batch.alter_column("book_id", existing_type=sa.Uuid(), nullable=False)
        batch.create_foreign_key(
            "fk_postings_transaction_book", "transactions", ["transaction_id", "book_id"], ["id", "book_id"]
        )
        batch.create_foreign_key("fk_postings_account_book", "accounts", ["account_id", "book_id"], ["id", "book_id"])
    op.create_index(op.f("ix_accounts_book_id"), "accounts", ["book_id"], unique=False)
    op.create_index(op.f("ix_transactions_book_id"), "transactions", ["book_id"], unique=False)
    _swap_unique("uq_accounts_user_root_name", "uq_accounts_book_root_name", "book_id", "name", "parent_id IS NULL")
    _swap_unique(
        "uq_accounts_user_system_key", "uq_accounts_book_system_key", "book_id", "system_key", "system_key IS NOT NULL"
    )


def downgrade() -> None:
    _swap_unique("uq_accounts_book_root_name", "uq_accounts_user_root_name", "user_id", "name", "parent_id IS NULL")
    _swap_unique(
        "uq_accounts_book_system_key", "uq_accounts_user_system_key", "user_id", "system_key", "system_key IS NOT NULL"
    )
    op.drop_index(op.f("ix_transactions_book_id"), table_name="transactions")
    op.drop_index(op.f("ix_accounts_book_id"), table_name="accounts")
    with op.batch_alter_table("postings") as batch:
        batch.drop_constraint("fk_postings_account_book", type_="foreignkey")
        batch.drop_constraint("fk_postings_transaction_book", type_="foreignkey")
        batch.drop_column("book_id")
    with op.batch_alter_table("transactions") as batch:
        batch.drop_constraint("fk_transactions_book", type_="foreignkey")
        batch.drop_constraint("uq_transactions_id_book", type_="unique")
        batch.drop_column("book_id")
    with op.batch_alter_table("accounts") as batch:
        batch.drop_constraint("fk_accounts_parent_book", type_="foreignkey")
    with op.batch_alter_table("accounts") as batch:
        batch.drop_constraint("fk_accounts_book", type_="foreignkey")
        batch.drop_constraint("uq_accounts_id_book", type_="unique")
        batch.drop_column("book_id")
    op.drop_index("uq_books_user", table_name="books")
    op.drop_table("books")
