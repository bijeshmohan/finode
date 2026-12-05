"""Investment and Loan: two account types outside the budget

Revision ID: d4f6b8c0e2a3
Revises: c3e5a7b9d1f2
Create Date: 2026-12-05 04:30:00.000000

`accounts.type` may now also be `assets.investment` (Investment, under Assets) or `liabilities.loan` (Loan, under
Liabilities). Their parent accounts are made for each person the first time their accounts are read
(`AccountService._ensure_roots`), as for a new person. A saved order of the types gets the two at its end. Nothing is
moved. The downgrade refuses while any account has one of the two types.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4f6b8c0e2a3"
down_revision: str | Sequence[str] | None = "c3e5a7b9d1f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW = ("assets.investment", "liabilities.loan")
OLD_CHECK = "type IS NULL OR type IN ('assets.cash', 'liabilities.cards')"
NEW_CHECK = "type IS NULL OR type IN ('assets.cash', 'liabilities.cards', 'assets.investment', 'liabilities.loan')"
OLD_ORDER = "assets.cash,liabilities.cards"
NEW_ORDER = "assets.cash,liabilities.cards,assets.investment,liabilities.loan"


def upgrade() -> None:
    connection = op.get_bind()
    with op.batch_alter_table("accounts") as batch:
        batch.drop_constraint("ck_accounts_type", type_="check")
        batch.create_check_constraint("ck_accounts_type", NEW_CHECK)
    for user_id, saved in connection.execute(sa.text("SELECT user_id, account_type_order FROM profiles")).all():
        keys = [k for k in (saved or OLD_ORDER).split(",") if k and k not in NEW]
        connection.execute(
            sa.text("UPDATE profiles SET account_type_order = :o WHERE user_id = :u"),
            {"o": ",".join([*keys, *NEW]), "u": user_id},
        )
    with op.batch_alter_table("profiles") as batch:
        batch.alter_column("account_type_order", existing_type=sa.String(length=80), server_default=NEW_ORDER)


def downgrade() -> None:
    connection = op.get_bind()
    used = connection.execute(
        sa.text("SELECT count(*) FROM accounts WHERE type IN :new").bindparams(sa.bindparam("new", expanding=True)),
        {"new": list(NEW)},
    ).scalar()
    if used:
        raise RuntimeError(f"{used} Investment or Loan accounts exist: close and move them before going back")
    connection.execute(
        sa.text("DELETE FROM accounts WHERE system_key IN :new").bindparams(sa.bindparam("new", expanding=True)),
        {"new": list(NEW)},
    )
    for user_id, saved in connection.execute(sa.text("SELECT user_id, account_type_order FROM profiles")).all():
        keys = [k for k in (saved or OLD_ORDER).split(",") if k and k not in NEW]
        connection.execute(
            sa.text("UPDATE profiles SET account_type_order = :o WHERE user_id = :u"),
            {"o": ",".join(keys) or OLD_ORDER, "u": user_id},
        )
    with op.batch_alter_table("accounts") as batch:
        batch.drop_constraint("ck_accounts_type", type_="check")
        batch.create_check_constraint("ck_accounts_type", OLD_CHECK)
    with op.batch_alter_table("profiles") as batch:
        batch.alter_column("account_type_order", existing_type=sa.String(length=80), server_default=OLD_ORDER)
