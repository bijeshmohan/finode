"""a person's accounts inside and outside the budget

Revision ID: c0e2a4b6d8f1
Revises: b8d0f2a4c6e7
Create Date: 2026-12-08 16:00:00.000000

Each person had two accounts, `Assets › Contacts › X` and `Liabilities › Contacts › X`, inside the budget. Now X is an
account that holds two (the owner's choice, 2026-12-08): `Inside`, inside the budget as before, and `Outside`, outside it
like a Reserve or a Loan (a large loan to or from the person): `Assets › Contacts › X › Inside`. The account that was X
becomes `Inside` and keeps its id and entries, so no balance or budget moves; X is made new above it (role `assets` /
`liabilities` in `contact_accounts`), and `Outside` (type `assets.contacts.outside` / `liabilities.contacts.outside`,
roles `receivable_outside` / `payable_outside`) next to it.

`accounts.type` grows to 40 characters, `contact_accounts.role` to 20, and `party_obligations` gets `outside` (false for
everything owed so far).

The downgrade refuses while anything was ever posted to an Outside account or is owed outside; otherwise it puts each
Inside account back in X's place, named X, and removes X and Outside.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "c0e2a4b6d8f1"
down_revision: str | Sequence[str] | None = "b8d0f2a4c6e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TYPES = "'assets.cash', 'liabilities.cards', 'assets.investment', 'liabilities.loan', 'assets.contacts', 'liabilities.contacts'"
OLD_TYPES = f"type IS NULL OR type IN ({TYPES})"
NEW_TYPES = f"type IS NULL OR type IN ({TYPES}, 'assets.contacts.outside', 'liabilities.contacts.outside')"
OLD_ROLES = "role IN ('receivable', 'payable')"
NEW_ROLES = "role IN ('receivable', 'payable', 'receivable_outside', 'payable_outside', 'assets', 'liabilities')"
# role inside -> (the person's own account's role, the Outside account's role and type)
SIDES = {
    "receivable": ("assets", "receivable_outside", "assets.contacts.outside"),
    "payable": ("liabilities", "payable_outside", "liabilities.contacts.outside"),
}


def _uuid(value: object) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


def upgrade() -> None:
    connection = op.get_bind()
    with op.batch_alter_table("accounts") as batch:
        batch.drop_constraint("ck_accounts_type", type_="check")
        batch.alter_column("type", type_=sa.String(length=40), existing_type=sa.String(length=20))
        batch.create_check_constraint("ck_accounts_type", NEW_TYPES)
    with op.batch_alter_table("contact_accounts") as batch:
        batch.drop_constraint("ck_contact_accounts_role", type_="check")
        batch.alter_column("role", type_=sa.String(length=20), existing_type=sa.String(length=10))
        batch.create_check_constraint("ck_contact_accounts_role", NEW_ROLES)
    with op.batch_alter_table("party_obligations") as batch:
        batch.add_column(sa.Column("outside", sa.Boolean(), nullable=False, server_default=sa.false()))

    links = connection.execute(
        sa.text(
            "SELECT l.account_id, l.role, l.user_id, l.contact_id, a.name, a.parent_id FROM contact_accounts l "
            "JOIN accounts a ON a.id = l.account_id"
        )
    ).all()
    now = datetime.now(UTC)
    insert_account = sa.text(
        "INSERT INTO accounts (id, user_id, name, details, parent_id, type, bill_rounding, pinned, created, updated) "
        "VALUES (:id, :u, :n, NULL, :p, :k, 'none', :no, :t, :t)"
    ).bindparams(
        sa.bindparam("id", type_=sa.Uuid()),
        sa.bindparam("p", type_=sa.Uuid()),
        sa.bindparam("t", type_=sa.DateTime(timezone=True)),
    )
    insert_link = sa.text(
        "INSERT INTO contact_accounts (id, user_id, contact_id, account_id, role, created) "
        "VALUES (:id, :u, :c, :a, :r, :t)"
    ).bindparams(
        sa.bindparam("id", type_=sa.Uuid()),
        sa.bindparam("a", type_=sa.Uuid()),
        sa.bindparam("t", type_=sa.DateTime(timezone=True)),
    )
    for link in links:
        if link.role not in SIDES:
            continue
        person_role, outside_role, outside_type = SIDES[link.role]
        person, outside = uuid4(), uuid4()
        connection.execute(
            insert_account,
            {
                "id": person,
                "u": link.user_id,
                "n": link.name,
                "p": _uuid(link.parent_id),
                "k": None,
                "no": False,
                "t": now,
            },
        )
        connection.execute(
            sa.text("UPDATE accounts SET parent_id = :p, name = 'Inside' WHERE id = :id").bindparams(
                sa.bindparam("p", type_=sa.Uuid())
            ),
            {"p": person, "id": link.account_id},
        )
        connection.execute(
            insert_account,
            {"id": outside, "u": link.user_id, "n": "Outside", "p": person, "k": outside_type, "no": False, "t": now},
        )
        for account_id, role in ((person, person_role), (outside, outside_role)):
            connection.execute(
                insert_link,
                {"id": uuid4(), "u": link.user_id, "c": link.contact_id, "a": account_id, "r": role, "t": now},
            )


def downgrade() -> None:
    connection = op.get_bind()
    used = connection.execute(
        sa.text(
            "SELECT count(*) FROM postings WHERE account_id IN "
            "(SELECT account_id FROM contact_accounts WHERE role IN ('receivable_outside', 'payable_outside'))"
        )
    ).scalar()
    owed = connection.execute(sa.text("SELECT count(*) FROM party_obligations WHERE outside")).scalar()
    if used or owed:
        raise RuntimeError("money was recorded outside the budget with people: reverse it before going back")
    people = {
        (r.contact_id, r.role): (_uuid(r.account_id), r.name, _uuid(r.parent_id))
        for r in connection.execute(
            sa.text(
                "SELECT l.contact_id, l.role, l.account_id, a.name, a.parent_id FROM contact_accounts l "
                "JOIN accounts a ON a.id = l.account_id WHERE l.role IN ('assets', 'liabilities')"
            )
        ).all()
    }
    inside = connection.execute(
        sa.text("SELECT contact_id, role, account_id FROM contact_accounts WHERE role IN ('receivable', 'payable')")
    ).all()
    for link in inside:
        person_role = SIDES[link.role][0]
        found = people.get((link.contact_id, person_role))
        if found is None:
            continue
        _, name, parent_id = found
        connection.execute(
            sa.text("UPDATE accounts SET parent_id = :p, name = :n WHERE id = :id").bindparams(
                sa.bindparam("p", type_=sa.Uuid())
            ),
            {"p": parent_id, "n": name, "id": link.account_id},
        )
    gone = [
        _uuid(r.account_id)
        for r in connection.execute(
            sa.text(
                "SELECT account_id FROM contact_accounts "
                "WHERE role IN ('receivable_outside', 'payable_outside', 'assets', 'liabilities')"
            )
        ).all()
    ]
    connection.execute(
        sa.text(
            "DELETE FROM contact_accounts WHERE role IN ('receivable_outside', 'payable_outside', 'assets', 'liabilities')"
        )
    )
    delete = sa.text("DELETE FROM accounts WHERE id = :id").bindparams(sa.bindparam("id", type_=sa.Uuid()))
    outside_ids = {
        _uuid(r.id)
        for r in connection.execute(
            sa.text("SELECT id FROM accounts WHERE type IN ('assets.contacts.outside', 'liabilities.contacts.outside')")
        ).all()
    }
    # Outside first: it sits under the person's own account.
    for account_id in [i for i in gone if i in outside_ids] + [i for i in gone if i not in outside_ids]:
        connection.execute(delete, {"id": account_id})
    with op.batch_alter_table("party_obligations") as batch:
        batch.drop_column("outside")
    with op.batch_alter_table("contact_accounts") as batch:
        batch.drop_constraint("ck_contact_accounts_role", type_="check")
        batch.alter_column("role", type_=sa.String(length=10), existing_type=sa.String(length=20))
        batch.create_check_constraint("ck_contact_accounts_role", OLD_ROLES)
    with op.batch_alter_table("accounts") as batch:
        batch.drop_constraint("ck_accounts_type", type_="check")
        batch.alter_column("type", type_=sa.String(length=20), existing_type=sa.String(length=40))
        batch.create_check_constraint("ck_accounts_type", OLD_TYPES)
