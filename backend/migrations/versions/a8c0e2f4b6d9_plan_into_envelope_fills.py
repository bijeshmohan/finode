"""The monthly plan becomes envelope fills

Revision ID: a8c0e2f4b6d9
Revises: f7a9c1e3b5d8
Create Date: 2026-12-19 10:00:00.000000

Classic envelopes (docs/developer/reference/budget.md,
the owner's choice 2026-12-17), step 4: every row of the monthly plan
(`budget_allocations`) becomes an envelope move dated the 1st of its month, as the envelopes already read it: a positive
amount a fill from Unallocated, a negative one a take-back to Unallocated. Then the plan's table goes. The downgrade
brings the table back with every move made here (each a fill or take-back on the 1st with no note) folded into its
month again; moves made since stay moves.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "a8c0e2f4b6d9"
down_revision: str | Sequence[str] | None = "f7a9c1e3b5d8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written by this migration: told apart from the person's own moves by this note, so the downgrade takes only these.
NOTE = "From the monthly budget"

plan = sa.table(
    "budget_allocations",
    sa.column("id", sa.Uuid()),
    sa.column("user_id", sa.Uuid()),
    sa.column("month", sa.Date()),
    sa.column("category_id", sa.Uuid()),
    sa.column("amount", sa.Numeric(24, 8)),
    sa.column("created", sa.DateTime(timezone=True)),
    sa.column("updated", sa.DateTime(timezone=True)),
)
moves = sa.table(
    "envelope_moves",
    sa.column("id", sa.Uuid()),
    sa.column("user_id", sa.Uuid()),
    sa.column("date", sa.Date()),
    sa.column("from_category_id", sa.Uuid()),
    sa.column("to_category_id", sa.Uuid()),
    sa.column("amount", sa.Numeric(24, 8)),
    sa.column("note", sa.String()),
    sa.column("created", sa.DateTime(timezone=True)),
    sa.column("updated", sa.DateTime(timezone=True)),
)


def upgrade() -> None:
    conn = op.get_bind()
    now = datetime.now(UTC)
    rows = conn.execute(sa.select(plan.c.user_id, plan.c.month, plan.c.category_id, plan.c.amount)).all()
    made = [
        {
            "id": uuid4(),
            "user_id": user_id,
            "date": month,
            "from_category_id": None if amount > 0 else category_id,
            "to_category_id": category_id if amount > 0 else None,
            "amount": abs(amount),
            "note": NOTE,
            "created": now,
            "updated": now,
        }
        for user_id, month, category_id, amount in rows
        if amount != 0
    ]
    if made:
        op.bulk_insert(moves, made)
    op.drop_table("budget_allocations")


def downgrade() -> None:
    op.create_table(
        "budget_allocations",
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(24, 8), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"]),
        sa.ForeignKeyConstraint(
            ["category_id"], ["budget_categories.id"], name="fk_budget_allocations_category_id"
        ),  # named as migration c7e9a1b3d5f8 made it, so its downgrade can drop it
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_budget_allocations_user_id"), "budget_allocations", ["user_id"], unique=False)
    op.create_index(op.f("ix_budget_allocations_category_id"), "budget_allocations", ["category_id"], unique=False)
    op.create_index(
        "uq_budget_allocations_category", "budget_allocations", ["user_id", "month", "category_id"], unique=True
    )
    conn = op.get_bind()
    ours = conn.execute(
        sa.select(
            moves.c.id, moves.c.user_id, moves.c.date, moves.c.from_category_id, moves.c.to_category_id, moves.c.amount
        ).where(moves.c.note == NOTE)
    ).all()
    totals: dict[tuple, object] = {}
    for _id, user_id, day, source, target, amount in ours:
        key = (user_id, day, target or source)
        totals[key] = totals.get(key, 0) + (amount if target is not None else -amount)
    now = datetime.now(UTC)
    rows = [
        {"id": uuid4(), "user_id": u, "month": m, "category_id": c, "amount": a, "created": now, "updated": now}
        for (u, m, c), a in totals.items()
        if a != 0
    ]
    if rows:
        op.bulk_insert(plan, rows)
    conn.execute(sa.delete(moves).where(moves.c.note == NOTE))
