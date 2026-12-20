"""Categories are accounts (2026-12-19, docs/developer/categories-and-envelopes.md): a leaf one level under the
Expenses or Income root, with an icon and a colour (`accounts.icon`, `accounts.tint`). This module names their two
kinds and works out, in SQL, which category a line is on."""

from enum import StrEnum
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped
from sqlalchemy.sql.elements import ColumnElement


class CategoryKind(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"


# The root each kind of category sits under, and the kind each root stands for.
ROOT_KINDS: dict[str, str] = {"Expenses": CategoryKind.EXPENSE.value, "Income": CategoryKind.INCOME.value}


def line_category(account_id: ColumnElement[Any] | Mapped[Any]) -> ColumnElement[Any]:
    """The category a line on `account_id` is on, as a correlated SQL expression: the account itself when it is a
    category (a leaf under Expenses or Income) or one of those two roots (a line not yet categorised), else null. Read
    by the `category_id` of postings and recurring rows; nothing writes it: a line is categorised by moving it to the
    category's account."""
    line_account = sa.table("accounts", sa.column("id", sa.Uuid()), sa.column("name"), sa.column("parent_id")).alias(
        "line_account"
    )
    line_parent = sa.table("accounts", sa.column("id", sa.Uuid()), sa.column("name"), sa.column("parent_id")).alias(
        "line_parent"
    )
    roots = list(ROOT_KINDS)
    return (
        sa.select(
            sa.case(
                (sa.and_(line_account.c.parent_id.is_(None), line_account.c.name.in_(roots)), line_account.c.id),
                (sa.and_(line_parent.c.parent_id.is_(None), line_parent.c.name.in_(roots)), line_account.c.id),
                else_=sa.null(),
            )
        )
        .select_from(line_account.outerjoin(line_parent, line_parent.c.id == line_account.c.parent_id))
        .where(line_account.c.id == account_id)
        .correlate_except(line_account, line_parent)
        .scalar_subquery()
    )
