"""People's accounts under the four types

Revision ID: b5d7f9a1c3e6
Revises: a4c6e8f0b2d5
Create Date: 2026-12-22 18:00:00.000000

A person's accounts become accounts of the four types (the owner's choice, 2026-12-22), each named after the person under
that type's own Contacts (`accounts.system_key` `<type>.contacts`):

    Assets › Contacts › X › Inside        → Assets › Cash › Contacts › X
    Assets › Contacts › X › Outside       → Assets › Reserve › Contacts › X
    Liabilities › Contacts › X › Inside   → Liabilities › Credit › Contacts › X
    Liabilities › Contacts › X › Outside  → Liabilities › Loan › Contacts › X

They keep their ids and entries, and each stays on its side of the budget's edge, so no balance and nothing in the budget
moves. The account named X that held the pair and the two old Contacts parents go. Whose an account is moves onto the
account (`accounts.contact_id`), and `contact_accounts` goes: the type says what the account stands for.

The downgrade puts the old tree and the table back.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "b5d7f9a1c3e6"
down_revision: str | Sequence[str] | None = "a4c6e8f0b2d5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TYPES = "'assets.cash', 'liabilities.cards', 'assets.investment', 'liabilities.loan'"
OLD_TYPES = (
    f"type IS NULL OR type IN ({TYPES}, 'assets.contacts', 'liabilities.contacts', "
    "'assets.contacts.outside', 'liabilities.contacts.outside')"
)
NEW_TYPES = f"type IS NULL OR type IN ({TYPES})"
ROLES = "role IN ('receivable', 'payable', 'receivable_outside', 'payable_outside', 'assets', 'liabilities')"
# (role, old type, new type, root, the type's name, what its Contacts says)
MOVES = (
    ("receivable", "assets.contacts", "assets.cash", "Assets", "Cash", "What people owe you"),
    ("payable", "liabilities.contacts", "liabilities.cards", "Liabilities", "Credit", "What you owe people"),
    ("receivable_outside", "assets.contacts.outside", "assets.investment", "Assets", "Reserve", "What people owe you"),
    (
        "payable_outside",
        "liabilities.contacts.outside",
        "liabilities.loan",
        "Liabilities",
        "Loan",
        "What you owe people",
    ),
)
UID = sa.Uuid()
WHEN = sa.DateTime(timezone=True)

accounts = sa.table(
    "accounts",
    sa.column("id", UID),
    sa.column("user_id", UID),
    sa.column("book_id", UID),
    sa.column("name", sa.String),
    sa.column("details", sa.String),
    sa.column("parent_id", UID),
    sa.column("type", sa.String),
    sa.column("system_key", sa.String),
    sa.column("contact_id", UID),
    sa.column("bill_rounding", sa.String),
    sa.column("pinned", sa.Boolean),
    sa.column("created", WHEN),
    sa.column("updated", WHEN),
)
contacts = sa.table("contacts", sa.column("id", UID), sa.column("name", sa.String))
links = sa.table(
    "contact_accounts",
    sa.column("id", UID),
    sa.column("user_id", UID),
    sa.column("contact_id", UID),
    sa.column("account_id", UID),
    sa.column("role", sa.String),
    sa.column("created", WHEN),
)


def _account(user_id: UUID, book_id: UUID, name: str, parent_id: UUID, **more: object) -> dict:
    now = datetime.now(UTC)
    row = {
        "id": uuid4(),
        "user_id": user_id,
        "book_id": book_id,
        "name": name,
        "details": None,
        "parent_id": parent_id,
        "type": None,
        "system_key": None,
        "bill_rounding": "none",
        "pinned": False,
        "created": now,
        "updated": now,
    }
    return row | more


def _system_accounts(connection: sa.Connection) -> dict[tuple[UUID, str], UUID]:
    """Each book's own parents by their key, and its roots by name."""
    found: dict[tuple[UUID, str], UUID] = {}
    for row in connection.execute(
        sa.select(accounts.c.id, accounts.c.book_id, accounts.c.name, accounts.c.system_key).where(
            sa.or_(accounts.c.parent_id.is_(None), accounts.c.system_key.is_not(None))
        )
    ):
        found[row.book_id, row.system_key or row.name] = row.id
    return found


def upgrade() -> None:
    connection = op.get_bind()
    with op.batch_alter_table("accounts") as batch:
        batch.drop_constraint("ck_accounts_type", type_="check")
        batch.add_column(sa.Column("contact_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key("fk_accounts_contact", "contacts", ["contact_id"], ["id"])

    system = _system_accounts(connection)
    new: list[dict] = []
    for role, _, key, root, type_name, details in MOVES:
        people = connection.execute(
            sa.select(links.c.account_id, links.c.contact_id, accounts.c.user_id, accounts.c.book_id, contacts.c.name)
            .join_from(links, accounts, accounts.c.id == links.c.account_id)
            .join(contacts, contacts.c.id == links.c.contact_id)
            .where(links.c.role == role)
        ).all()
        for book_id, user_id in {(p.book_id, p.user_id) for p in people}:
            if (book_id, key) not in system:  # a book nobody opened since the type came
                row = _account(
                    user_id,
                    book_id,
                    type_name,
                    system[book_id, root],
                    system_key=key,
                    details=f"Your {type_name} accounts",
                )
                new.append(row)
                system[book_id, key] = row["id"]
            row = _account(
                user_id, book_id, "Contacts", system[book_id, key], system_key=f"{key}.contacts", details=details
            )
            new.append(row)
            system[book_id, f"{key}.contacts"] = row["id"]
        if new:
            connection.execute(sa.insert(accounts), new)
            new = []
        if people:
            connection.execute(
                sa.update(accounts)
                .where(accounts.c.id == sa.bindparam("account"))
                .values(
                    parent_id=sa.bindparam("holder", type_=UID),
                    name=sa.bindparam("person"),
                    type=key,
                    contact_id=sa.bindparam("contact", type_=UID),
                ),
                [
                    {
                        "account": p.account_id,
                        "holder": system[p.book_id, f"{key}.contacts"],
                        "person": p.name,
                        "contact": p.contact_id,
                    }
                    for p in people
                ],
            )

    holders = list(
        connection.execute(sa.select(links.c.account_id).where(links.c.role.in_(("assets", "liabilities")))).scalars()
    )
    op.drop_table("contact_accounts")
    for account_id in holders:  # the accounts named after a person that held the pair: empty now
        connection.execute(sa.delete(accounts).where(accounts.c.id == account_id))
    connection.execute(
        sa.delete(accounts).where(accounts.c.system_key.in_(("assets.contacts", "liabilities.contacts")))
    )
    with op.batch_alter_table("accounts") as batch:
        batch.create_check_constraint("ck_accounts_type", NEW_TYPES)
        batch.create_check_constraint("ck_accounts_contact_has_type", "contact_id IS NULL OR type IS NOT NULL")
        batch.create_index(
            "uq_accounts_contact_type",
            ["contact_id", "type"],
            unique=True,
            sqlite_where=sa.text("contact_id IS NOT NULL"),
            postgresql_where=sa.text("contact_id IS NOT NULL"),
        )


def downgrade() -> None:
    connection = op.get_bind()
    op.create_table(
        "contact_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("created", WHEN, nullable=False),
        sa.CheckConstraint(ROLES, name="ck_contact_accounts_role"),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"]),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("contact_id", "role", name="uq_contact_accounts_contact_role"),
        sa.UniqueConstraint("account_id", name="uq_contact_accounts_account"),
    )
    op.create_index("ix_contact_accounts_user", "contact_accounts", ["user_id"])
    if connection.dialect.name == "postgresql":
        op.execute("ALTER TABLE contact_accounts ENABLE ROW LEVEL SECURITY")
    with op.batch_alter_table("accounts") as batch:
        batch.drop_index("uq_accounts_contact_type")
        batch.drop_constraint("ck_accounts_contact_has_type", type_="check")
        batch.drop_constraint("ck_accounts_type", type_="check")

    system = _system_accounts(connection)
    now = datetime.now(UTC)
    held: dict[tuple[UUID, str], UUID] = {}  # (contact, root) → the account named after them
    made: list[dict] = []
    tied: list[dict] = []
    moved: list[dict] = []
    for role, old_type, key, root, _, details in MOVES:
        people = connection.execute(
            sa.select(
                accounts.c.id, accounts.c.contact_id, accounts.c.user_id, accounts.c.book_id, accounts.c.name
            ).where(accounts.c.contact_id.is_not(None), accounts.c.type == key)
        ).all()
        side = root.lower()
        for p in people:
            parent_key = f"{side}.contacts"
            if (p.book_id, parent_key) not in system:
                row = _account(
                    p.user_id, p.book_id, "Contacts", system[p.book_id, root], system_key=parent_key, details=details
                )
                made.append(row)
                system[p.book_id, parent_key] = row["id"]
            if (p.contact_id, side) not in held:
                row = _account(p.user_id, p.book_id, p.name, system[p.book_id, parent_key])
                made.append(row)
                held[p.contact_id, side] = row["id"]
                tied.append({"user_id": p.user_id, "contact_id": p.contact_id, "account_id": row["id"], "role": side})
            tied.append({"user_id": p.user_id, "contact_id": p.contact_id, "account_id": p.id, "role": role})
            moved.append(
                {
                    "account": p.id,
                    "holder": held[p.contact_id, side],
                    "called": "Outside" if role.endswith("_outside") else "Inside",
                    "kind": old_type,
                }
            )
    if made:
        connection.execute(sa.insert(accounts), made)
        connection.execute(
            sa.update(accounts)
            .where(accounts.c.id == sa.bindparam("account"))
            .values(
                parent_id=sa.bindparam("holder", type_=UID), name=sa.bindparam("called"), type=sa.bindparam("kind")
            ),
            moved,
        )
        connection.execute(sa.insert(links), [{"id": uuid4(), "created": now, **row} for row in tied])
    connection.execute(
        sa.delete(accounts).where(accounts.c.system_key.in_([f"{key}.contacts" for _, _, key, *_ in MOVES]))
    )
    with op.batch_alter_table("accounts") as batch:
        batch.drop_constraint("fk_accounts_contact", type_="foreignkey")
        batch.drop_column("contact_id")
        batch.create_check_constraint("ck_accounts_type", OLD_TYPES)
