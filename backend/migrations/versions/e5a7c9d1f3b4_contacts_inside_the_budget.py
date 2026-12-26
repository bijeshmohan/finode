"""a person's accounts sit under Contacts, inside the budget; a debt can be forgiven

Revision ID: e5a7c9d1f3b4
Revises: d4f6b8c0e2a3
Create Date: 2026-12-05 06:00:00.000000

A person's two accounts, "Due from X" and "Due to X" straight under Assets and Liabilities, become X under a parent of
their own, `Contacts` (`accounts.system_key` `assets.contacts` / `liabilities.contacts`), and carry that key as their
type (`services/account_types.CONTACT_KEYS`), which puts them inside the budget. Only people who have contacts get the
two parents here; everyone else gets them the first time their accounts are read (`AccountService._ensure_roots`).

A settlement used to carry the category of a bill a friend paid on its line to "Due to X", so that the spending reached
the budget when it was paid back. Inside the budget the bill itself counts on its own day, so those categories are taken
off (past budgets shift once, as agreed: docs/developer/reference/budget.md). Entries, amounts and ids do not change.

`party_transactions.purpose` may now also be `forgiven` (a debt let go, under a category).

The downgrade puts the accounts back under their roots with their old names and no type, and drops the parents. The
categories taken off do not come back. It refuses while a forgiven debt is recorded.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "e5a7c9d1f3b4"
down_revision: str | Sequence[str] | None = "d4f6b8c0e2a3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KEYS = {
    "receivable": ("assets.contacts", "Assets", "Due from"),
    "payable": ("liabilities.contacts", "Liabilities", "Due to"),
}
DETAILS = {"assets.contacts": "What people owe you", "liabilities.contacts": "What you owe people"}
OLD_TYPES = "type IS NULL OR type IN ('assets.cash', 'liabilities.cards', 'assets.investment', 'liabilities.loan')"
NEW_TYPES = (
    "type IS NULL OR type IN ('assets.cash', 'liabilities.cards', 'assets.investment', 'liabilities.loan', "
    "'assets.contacts', 'liabilities.contacts')"
)
PURPOSES = "'loan', 'borrowing', 'advance', 'gift', 'expense', 'settlement', 'opening', 'netoff', 'income'"
OLD_PURPOSE = f"purpose IN ({PURPOSES})"
NEW_PURPOSE = f"purpose IN ({PURPOSES}, 'forgiven')"


def upgrade() -> None:
    connection = op.get_bind()
    with op.batch_alter_table("accounts") as batch:
        batch.drop_constraint("ck_accounts_type", type_="check")
        batch.create_check_constraint("ck_accounts_type", NEW_TYPES)
    with op.batch_alter_table("party_transactions") as batch:
        batch.drop_constraint("ck_party_transactions_purpose", type_="check")
        batch.create_check_constraint("ck_party_transactions_purpose", NEW_PURPOSE)

    links = connection.execute(
        sa.text(
            "SELECT l.account_id, l.role, l.user_id, c.name FROM contact_accounts l "
            "JOIN contacts c ON c.id = l.contact_id"
        )
    ).all()
    users = {link.user_id for link in links}
    roots = {
        (r.user_id, r.name): r.id
        for r in connection.execute(
            sa.text(
                "SELECT id, user_id, name FROM accounts WHERE parent_id IS NULL AND name IN ('Assets', 'Liabilities')"
            )
        ).all()
    }
    have = {
        (r.user_id, r.system_key): r.id
        for r in connection.execute(
            sa.text(
                "SELECT id, user_id, system_key FROM accounts "
                "WHERE system_key IN ('assets.contacts', 'liabilities.contacts')"
            )
        ).all()
    }
    now = datetime.now(UTC)
    # A uuid either way: the update below binds it as one, and SQLite hands back text.
    parents: dict[tuple, UUID] = {k: v if isinstance(v, UUID) else UUID(str(v)) for k, v in have.items()}
    for user_id in users:
        for key, root, _ in KEYS.values():
            if (user_id, key) in parents:
                continue
            parent = uuid4()
            connection.execute(
                sa.text(
                    "INSERT INTO accounts (id, user_id, name, details, parent_id, system_key, bill_rounding, pinned, "
                    "created, updated) VALUES (:id, :u, 'Contacts', :d, :p, :k, 'none', :no, :t, :t)"
                ).bindparams(sa.bindparam("id", type_=sa.Uuid()), sa.bindparam("t", type_=sa.DateTime(timezone=True))),
                {
                    "id": parent,
                    "u": user_id,
                    "d": DETAILS[key],
                    "p": roots[(user_id, root)],
                    "k": key,
                    "no": False,
                    "t": now,
                },
            )
            parents[(user_id, key)] = parent
    for link in links:
        key, _, _ = KEYS[link.role]
        connection.execute(
            sa.text("UPDATE accounts SET parent_id = :p, type = :k, name = :n, pinned = :no WHERE id = :id").bindparams(
                sa.bindparam("p", type_=sa.Uuid())
            ),
            {"p": parents[(link.user_id, key)], "k": key, "n": link.name, "no": False, "id": link.account_id},
        )
    connection.execute(
        sa.text(
            "UPDATE postings SET category_id = NULL WHERE category_id IS NOT NULL "
            "AND account_id IN (SELECT account_id FROM contact_accounts)"
        )
    )


def downgrade() -> None:
    connection = op.get_bind()
    forgiven = connection.execute(
        sa.text("SELECT count(*) FROM party_transactions WHERE purpose = 'forgiven'")
    ).scalar()
    if forgiven:
        raise RuntimeError(f"{forgiven} forgiven debts are recorded: reverse them before going back")
    links = connection.execute(
        sa.text(
            "SELECT l.account_id, l.role, l.user_id, c.name FROM contact_accounts l "
            "JOIN contacts c ON c.id = l.contact_id"
        )
    ).all()
    roots = {
        (r.user_id, r.name): r.id
        for r in connection.execute(
            sa.text(
                "SELECT id, user_id, name FROM accounts WHERE parent_id IS NULL AND name IN ('Assets', 'Liabilities')"
            )
        ).all()
    }
    for link in links:
        _, root, label = KEYS[link.role]
        connection.execute(
            sa.text("UPDATE accounts SET parent_id = :p, type = NULL, name = :n WHERE id = :id"),
            {"p": roots[(link.user_id, root)], "n": f"{label} {link.name}"[:40], "id": link.account_id},
        )
    connection.execute(sa.text("DELETE FROM accounts WHERE system_key IN ('assets.contacts', 'liabilities.contacts')"))
    with op.batch_alter_table("accounts") as batch:
        batch.drop_constraint("ck_accounts_type", type_="check")
        batch.create_check_constraint("ck_accounts_type", OLD_TYPES)
    with op.batch_alter_table("party_transactions") as batch:
        batch.drop_constraint("ck_party_transactions_purpose", type_="check")
        batch.create_check_constraint("ck_party_transactions_purpose", OLD_PURPOSE)
