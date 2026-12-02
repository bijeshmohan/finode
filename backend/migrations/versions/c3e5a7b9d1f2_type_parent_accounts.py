"""the account types are parent accounts: Cash and Credit

Revision ID: c3e5a7b9d1f2
Revises: b2d4f6a8c0e1
Create Date: 2026-12-02 18:00:00.000000

Bank Account, Cash and Prepaid Wallet fold into one type, Cash (`assets.cash`); Credit Card becomes Credit (its key,
`liabilities.cards`, stays). Each type gets its own parent account under its root (`accounts.system_key` = the type's
key, one per person), and every account of the type moves under it: `Assets › Cash › HDFC`. A person's saved order of
the types is rewritten to the two. Nothing else moves; balances, entries and names stay as they were. The downgrade
moves the accounts back under their roots and drops the parents; the folded types do not come back (every asset account
stays Cash).
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "c3e5a7b9d1f2"
down_revision: str | Sequence[str] | None = "b2d4f6a8c0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TYPES = {"assets.cash": ("Cash", "Assets"), "liabilities.cards": ("Credit", "Liabilities")}
FOLDED = ("assets.bank", "assets.wallet")
OLD_CHECK = "type IS NULL OR type IN ('assets.bank', 'assets.cash', 'liabilities.cards', 'assets.wallet')"
NEW_CHECK = "type IS NULL OR type IN ('assets.cash', 'liabilities.cards')"
OLD_ORDER = "assets.bank,assets.cash,liabilities.cards,assets.wallet"
NEW_ORDER = "assets.cash,liabilities.cards"


def _order(saved: str | None) -> str:
    """A saved order of the four old types as the two new ones, each once, in the order they first come."""
    keys: list[str] = []
    for key in (saved or "").split(","):
        key = "assets.cash" if key in FOLDED else key
        if key in TYPES and key not in keys:
            keys.append(key)
    return ",".join(keys) if sorted(keys) == sorted(TYPES) else NEW_ORDER


def upgrade() -> None:
    connection = op.get_bind()
    typed_before = connection.execute(sa.text("SELECT count(*) FROM accounts WHERE type IS NOT NULL")).scalar()
    with op.batch_alter_table("accounts") as batch:
        batch.drop_constraint("ck_accounts_type", type_="check")
        batch.add_column(sa.Column("system_key", sa.String(length=40), nullable=True))
    connection.execute(
        sa.text("UPDATE accounts SET type = 'assets.cash' WHERE type IN :folded").bindparams(
            sa.bindparam("folded", expanding=True)
        ),
        {"folded": list(FOLDED)},
    )
    roots = connection.execute(
        sa.text("SELECT id, user_id, name FROM accounts WHERE parent_id IS NULL AND name IN ('Assets', 'Liabilities')")
    ).all()
    now = datetime.now(UTC)
    for root in roots:
        for key, (name, under) in TYPES.items():
            if root.name != under:
                continue
            parent = uuid4()
            connection.execute(
                sa.text(
                    "INSERT INTO accounts (id, user_id, name, details, parent_id, system_key, bill_rounding, pinned, "
                    "created, updated) VALUES (:id, :u, :n, :d, :p, :k, 'none', :no, :t, :t)"
                ).bindparams(sa.bindparam("id", type_=sa.Uuid()), sa.bindparam("t", type_=sa.DateTime(timezone=True))),
                {
                    "id": parent,
                    "u": root.user_id,
                    "n": name,
                    "d": f"Your {name} accounts",
                    "p": root.id,
                    "k": key,
                    "no": False,
                    "t": now,
                },
            )
            connection.execute(
                sa.text(
                    "UPDATE accounts SET parent_id = :parent WHERE user_id = :u AND type = :k AND parent_id = :root"
                ).bindparams(sa.bindparam("parent", type_=sa.Uuid())),
                {"parent": parent, "u": root.user_id, "k": key, "root": root.id},
            )
    stray = connection.execute(
        sa.text(
            "SELECT count(*) FROM accounts a JOIN accounts p ON p.id = a.parent_id "
            "WHERE a.type IS NOT NULL AND (p.system_key IS NULL OR p.system_key <> a.type)"
        )
    ).scalar()
    typed_after = connection.execute(sa.text("SELECT count(*) FROM accounts WHERE type IS NOT NULL")).scalar()
    if stray or typed_after != typed_before:
        raise RuntimeError(f"accounts left out of their type: {stray} misplaced, {typed_before} -> {typed_after}")
    for user_id, saved in connection.execute(sa.text("SELECT user_id, account_type_order FROM profiles")).all():
        connection.execute(
            sa.text("UPDATE profiles SET account_type_order = :o WHERE user_id = :u"),
            {"o": _order(saved), "u": user_id},
        )
    with op.batch_alter_table("accounts") as batch:
        batch.create_check_constraint("ck_accounts_type", NEW_CHECK)
        batch.create_index(
            "uq_accounts_user_system_key",
            ["user_id", "system_key"],
            unique=True,
            sqlite_where=sa.text("system_key IS NOT NULL"),
            postgresql_where=sa.text("system_key IS NOT NULL"),
        )
    with op.batch_alter_table("profiles") as batch:
        batch.alter_column("account_type_order", existing_type=sa.String(length=80), server_default=NEW_ORDER)


def downgrade() -> None:
    connection = op.get_bind()
    parents = connection.execute(sa.text("SELECT id, parent_id FROM accounts WHERE system_key IS NOT NULL")).all()
    for parent in parents:
        connection.execute(
            sa.text("UPDATE accounts SET parent_id = :root WHERE parent_id = :parent"),
            {"root": parent.parent_id, "parent": parent.id},
        )
    connection.execute(sa.text("DELETE FROM accounts WHERE system_key IS NOT NULL"))
    connection.execute(sa.text("UPDATE profiles SET account_type_order = :o"), {"o": OLD_ORDER})
    with op.batch_alter_table("accounts") as batch:
        batch.drop_index("uq_accounts_user_system_key")
        batch.drop_column("system_key")
        batch.drop_constraint("ck_accounts_type", type_="check")
        batch.create_check_constraint("ck_accounts_type", OLD_CHECK)
    with op.batch_alter_table("profiles") as batch:
        batch.alter_column("account_type_order", existing_type=sa.String(length=80), server_default=OLD_ORDER)
