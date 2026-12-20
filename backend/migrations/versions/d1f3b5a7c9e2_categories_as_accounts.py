"""Categories as accounts

Revision ID: d1f3b5a7c9e2
Revises: b9d1f3a5c7e0
Create Date: 2026-12-20 08:00:00.000000

The owner's rule (2026-12-19, docs/developer/categories-and-envelopes.md): Income and Expense categories are leaf
accounts one level under the Income and Expenses roots, and envelopes stand apart from them (migration b9d1f3a5c7e0).

Every category but the built-in Uncategorised becomes an account under its root with the **same id**, name, note,
icon, colour and closed day, so addresses, links and envelope ids keep working. Each line on a root that carried a
category moves to that category's account; a line with Uncategorised stays on the root (the root's own lines are what
waits to be categorised). A category on a line that is not on a root (SIP on a fund's line, EMI on a loan's) is
dropped: that entry is a transfer now, and its envelope split keeps the budget whole. Recurring rules move the same
way, and a shared bill's category points at the account. Then `postings.category_id`, the recurring rules' category
columns and `budget_categories` go. Before it finishes the migration checks that every account's balance, read the old
way (a category's lines on the root counted to the category), is the same; it refuses otherwise.

The downgrade makes the categories again from the accounts under the roots (same ids), moves their lines back to the
roots with the category on them and removes the accounts.
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d1f3b5a7c9e2"
down_revision: str | Sequence[str] | None = "b9d1f3a5c7e0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROOT_KINDS = {"Expenses": "spending", "Income": "earning"}
KIND_ROOTS = {kind: root for root, kind in ROOT_KINDS.items()}
UNCATEGORISED_ICON = "circle-dashed"

accounts = sa.table(
    "accounts",
    sa.column("created", sa.DateTime(timezone=True)),
    sa.column("updated", sa.DateTime(timezone=True)),
    sa.column("id", sa.Uuid()),
    sa.column("user_id", sa.Uuid()),
    sa.column("name", sa.String()),
    sa.column("details", sa.String()),
    sa.column("parent_id", sa.Uuid()),
    sa.column("closed_on", sa.Date()),
    sa.column("icon", sa.String()),
    sa.column("tint", sa.String()),
)
categories = sa.table(
    "budget_categories",
    sa.column("created", sa.DateTime(timezone=True)),
    sa.column("updated", sa.DateTime(timezone=True)),
    sa.column("id", sa.Uuid()),
    sa.column("user_id", sa.Uuid()),
    sa.column("name", sa.String()),
    sa.column("details", sa.String()),
    sa.column("kind", sa.String()),
    sa.column("system_key", sa.String()),
    sa.column("closed_on", sa.Date()),
    sa.column("icon", sa.String()),
    sa.column("tint", sa.String()),
)
postings = sa.table(
    "postings",
    sa.column("id", sa.Uuid()),
    sa.column("user_id", sa.Uuid()),
    sa.column("account_id", sa.Uuid()),
    sa.column("side", sa.String()),
    sa.column("amount", sa.Numeric(24, 8)),
    sa.column("category_id", sa.Uuid()),
)
rules = sa.table(
    "recurring_transactions",
    sa.column("id", sa.Uuid()),
    sa.column("user_id", sa.Uuid()),
    sa.column("from_account_id", sa.Uuid()),
    sa.column("to_account_id", sa.Uuid()),
    sa.column("category_id", sa.Uuid()),
)
rule_rows = sa.table(
    "recurring_postings",
    sa.column("id", sa.Uuid()),
    sa.column("user_id", sa.Uuid()),
    sa.column("account_id", sa.Uuid()),
    sa.column("category_id", sa.Uuid()),
)
shared = sa.table("shared_expenses", sa.column("category_id", sa.Uuid()), sa.column("category_account_id", sa.Uuid()))


def _roots(conn: sa.Connection) -> dict[tuple[UUID, str], UUID]:
    """Each person's Income and Expenses root accounts, by (person, root name)."""
    rows = conn.execute(
        sa.select(accounts.c.id, accounts.c.user_id, accounts.c.name).where(
            accounts.c.parent_id.is_(None), accounts.c.name.in_(list(ROOT_KINDS))
        )
    ).all()
    return {(r.user_id, r.name): r.id for r in rows}


def _balances(conn: sa.Connection, category_lines: bool) -> dict[UUID, Decimal]:
    """Every account's balance (debits less credits); with `category_lines`, a root's line that carries a category
    other than Uncategorised counts to that category instead (how the books read before this migration)."""
    found: dict[UUID, Decimal] = defaultdict(Decimal)
    columns = [postings.c.account_id, postings.c.side, postings.c.amount]
    if category_lines:
        columns.append(postings.c.category_id)
    real = {r.id for r in conn.execute(sa.select(categories.c.id).where(categories.c.system_key.is_(None)))}
    roots = set(_roots(conn).values())
    for line in conn.execute(sa.select(*columns)):
        amount = Decimal(str(line.amount))
        signed = amount if line.side == "DEBIT" else -amount
        account = line.account_id
        if category_lines and account in roots and line.category_id in real:
            account = line.category_id
        found[account] += signed
    return {k: v for k, v in found.items() if v != 0}


def upgrade() -> None:
    with op.batch_alter_table("accounts") as batch:
        batch.add_column(sa.Column("icon", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("tint", sa.String(length=12), nullable=True))
    conn = op.get_bind()
    before = _balances(conn, category_lines=True)
    roots = _roots(conn)
    now = datetime.now(UTC)

    rows = conn.execute(sa.select(*categories.c).where(categories.c.system_key.is_(None))).all()
    taken: dict[UUID, set[str]] = defaultdict(set)
    for r in conn.execute(sa.select(accounts.c.parent_id, accounts.c.name).where(accounts.c.parent_id.is_not(None))):
        taken[r.parent_id].add(r.name.casefold())
    made = []
    for c in rows:
        root = roots.get((c.user_id, KIND_ROOTS[c.kind]))
        if root is None:  # a person without the root (never seen): the category's lines cannot move
            continue
        name = c.name
        if name.casefold() in taken[root]:  # an older account already under the root has the name
            name = f"{c.name[:29]} (category)"
        taken[root].add(name.casefold())
        made.append(
            {
                "created": now,
                "updated": now,
                "id": c.id,
                "user_id": c.user_id,
                "name": name,
                "details": c.details,
                "parent_id": root,
                "closed_on": c.closed_on,
                "icon": c.icon,
                "tint": c.tint,
            }
        )
    if made:
        conn.execute(sa.insert(accounts), made)
    moved = {m["id"] for m in made}
    root_ids = list(roots.values())
    if moved and root_ids:
        conn.execute(
            sa.update(postings)
            .where(postings.c.account_id.in_(root_ids), postings.c.category_id.in_(moved))
            .values(account_id=postings.c.category_id)
        )
        conn.execute(
            sa.update(rule_rows)
            .where(rule_rows.c.account_id.in_(root_ids), rule_rows.c.category_id.in_(moved))
            .values(account_id=rule_rows.c.category_id)
        )
        for side in (rules.c.to_account_id, rules.c.from_account_id):
            conn.execute(
                sa.update(rules)
                .where(side.in_(root_ids), rules.c.category_id.in_(moved))
                .values({side.name: rules.c.category_id})
            )

    after = _balances(conn, category_lines=False)
    if before != after:
        differ = sorted(str(k) for k in set(before) | set(after) if before.get(k) != after.get(k))[:5]
        raise RuntimeError(f"categories as accounts would change balances (accounts {differ}); nothing was changed")

    with op.batch_alter_table("shared_expenses") as batch:
        batch.add_column(sa.Column("category_account_id", sa.Uuid(), nullable=True))
    if moved:
        conn.execute(
            sa.update(shared).where(shared.c.category_id.in_(moved)).values(category_account_id=shared.c.category_id)
        )
    _swap_shared_category("accounts")

    with op.batch_alter_table("postings") as batch:
        batch.drop_index("ix_postings_category_id")
        batch.drop_constraint("fk_postings_category_id", type_="foreignkey")
        batch.drop_column("category_id")
    with op.batch_alter_table("recurring_postings") as batch:
        batch.drop_constraint("fk_recurring_postings_category_id", type_="foreignkey")
        batch.drop_column("category_id")
    with op.batch_alter_table("recurring_transactions") as batch:
        batch.drop_constraint("fk_recurring_transactions_category_id", type_="foreignkey")
        batch.drop_column("category_id")
    op.drop_index("uq_budget_categories_user_system_key", table_name="budget_categories")
    op.drop_index(op.f("ix_budget_categories_user_id"), table_name="budget_categories")
    op.drop_table("budget_categories")


def _swap_shared_category(target: str) -> None:
    """A shared bill's category column, rebuilt to point at `target`: the copy made in `category_account_id` (only
    the ids that stand in `target`) takes the place of `category_id`, with its foreign key."""
    with op.batch_alter_table("shared_expenses") as batch:
        batch.drop_column("category_id")
    with op.batch_alter_table("shared_expenses") as batch:
        batch.alter_column("category_account_id", new_column_name="category_id", existing_type=sa.Uuid())
    with op.batch_alter_table("shared_expenses") as batch:
        batch.create_foreign_key("fk_shared_expenses_category_id", target, ["category_id"], ["id"])


def downgrade() -> None:
    op.create_table(
        "budget_categories",
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("details", sa.String(length=200), nullable=True),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("system_key", sa.String(length=40), nullable=True),
        sa.Column("closed_on", sa.Date(), nullable=True),
        sa.Column("icon", sa.String(length=40), nullable=False),
        sa.Column("tint", sa.String(length=12), nullable=True),
        sa.CheckConstraint("kind IN ('spending', 'earning')", name="ck_budget_categories_kind"),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_budget_categories_user_id"), "budget_categories", ["user_id"], unique=False)
    op.create_index(
        "uq_budget_categories_user_system_key",
        "budget_categories",
        ["user_id", "system_key"],
        unique=True,
        sqlite_where=sa.text("system_key IS NOT NULL"),
        postgresql_where=sa.text("system_key IS NOT NULL"),
    )
    with op.batch_alter_table("postings") as batch:
        batch.add_column(sa.Column("category_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key("fk_postings_category_id", "budget_categories", ["category_id"], ["id"])
        batch.create_index("ix_postings_category_id", ["category_id"])
    with op.batch_alter_table("recurring_postings") as batch:
        batch.add_column(sa.Column("category_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key("fk_recurring_postings_category_id", "budget_categories", ["category_id"], ["id"])
    with op.batch_alter_table("recurring_transactions") as batch:
        batch.add_column(sa.Column("category_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key("fk_recurring_transactions_category_id", "budget_categories", ["category_id"], ["id"])

    conn = op.get_bind()
    now = datetime.now(UTC)
    roots = _roots(conn)
    kind_of_root = {root_id: ROOT_KINDS[name] for (_, name), root_id in roots.items()}
    leaves = conn.execute(sa.select(*accounts.c).where(accounts.c.parent_id.in_(list(kind_of_root)))).all()
    if leaves:
        conn.execute(
            sa.insert(categories),
            [
                {
                    "created": now,
                    "updated": now,
                    "id": a.id,
                    "user_id": a.user_id,
                    "name": a.name,
                    "details": a.details,
                    "kind": kind_of_root[a.parent_id],
                    "system_key": None,
                    "closed_on": a.closed_on,
                    "icon": a.icon or "tag",
                    "tint": a.tint,
                }
                for a in leaves
            ],
        )
    parent = {a.id: a.parent_id for a in leaves}
    # Lines on the roots were Uncategorised: they get the built-in one of their kind, made per person when needed.
    uncategorised: dict[tuple[UUID, str], UUID] = {}

    def built_in(user_id: UUID, kind: str) -> UUID:
        key = (user_id, kind)
        if key not in uncategorised:
            category_id = uuid4()
            conn.execute(
                sa.insert(categories).values(
                    created=now,
                    updated=now,
                    id=category_id,
                    user_id=user_id,
                    name="Uncategorised",
                    kind=kind,
                    system_key=f"uncategorised.{kind}",
                    icon=UNCATEGORISED_ICON,
                )
            )
            uncategorised[key] = category_id
        return uncategorised[key]

    for line in conn.execute(
        sa.select(postings.c.id, postings.c.user_id, postings.c.account_id).where(
            postings.c.account_id.in_(list(kind_of_root) + list(parent))
        )
    ).all():
        if line.account_id in parent:
            values = {"account_id": parent[line.account_id], "category_id": line.account_id}
        else:
            values = {"category_id": built_in(line.user_id, kind_of_root[line.account_id])}
        conn.execute(sa.update(postings).where(postings.c.id == line.id).values(**values))
    for row in conn.execute(
        sa.select(rule_rows.c.id, rule_rows.c.account_id).where(rule_rows.c.account_id.in_(list(parent)))
    ).all():
        conn.execute(
            sa.update(rule_rows)
            .where(rule_rows.c.id == row.id)
            .values(account_id=parent[row.account_id], category_id=row.account_id)
        )
    for rule in conn.execute(sa.select(rules.c.id, rules.c.from_account_id, rules.c.to_account_id)).all():
        for side in ("to_account_id", "from_account_id"):
            account = getattr(rule, side)
            if account in parent:
                conn.execute(
                    sa.update(rules)
                    .where(rules.c.id == rule.id)
                    .values({side: parent[account], "category_id": account})
                )

    with op.batch_alter_table("shared_expenses") as batch:
        batch.add_column(sa.Column("category_account_id", sa.Uuid(), nullable=True))
    if parent:
        conn.execute(
            sa.update(shared)
            .where(shared.c.category_id.in_(list(parent)))
            .values(category_account_id=shared.c.category_id)
        )
    _swap_shared_category("budget_categories")
    if parent:
        conn.execute(sa.delete(accounts).where(accounts.c.id.in_(list(parent))))
    with op.batch_alter_table("accounts") as batch:
        batch.drop_column("tint")
        batch.drop_column("icon")
