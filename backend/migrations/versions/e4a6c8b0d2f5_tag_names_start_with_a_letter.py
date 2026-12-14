"""tag names: letters, digits and hyphens, starting with a letter

Revision ID: e4a6c8b0d2f5
Revises: d2f4a6c8e0b3
Create Date: 2026-12-14 15:00:00.000000

The owner's rules of 2026-12-14: a tag is letters, digits and hyphens, starts with a letter, does not end with a
hyphen and has no two hyphens together. Tags from before it are
renamed the way an old file's are (`finode/tags.older_name`, copied here so the migration never changes): `_` becomes
`-`, hyphens together become one, whatever comes before the first letter goes ("2025-diwali" is "diwali"). A new name one of the person's tags
already has merges the two, as renaming in the app does; recurring rules follow. Nothing to undo: the new names are
also good under the old rule.
"""

import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e4a6c8b0d2f5"
down_revision: str | Sequence[str] | None = "d2f4a6c8e0b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MAX_TAG = 30


def _name(value: str) -> str:
    name = re.sub(r"[\s_]+", "-", value.strip().lstrip("#").strip().lower())
    name = re.sub(r"-+", "-", re.sub(r"[^a-z0-9-]", "", name))
    name = re.sub(r"^[^a-z]+", "", name)[:MAX_TAG].rstrip("-")
    return name or "tag"


def upgrade() -> None:
    bind = op.get_bind()
    tags = sa.table("tags", sa.column("id"), sa.column("user_id"), sa.column("name"))
    links = sa.table("transaction_tags", sa.column("transaction_id"), sa.column("tag_id"))
    rules = sa.table("recurring_transactions", sa.column("id"), sa.column("user_id"), sa.column("tags", sa.JSON))

    rows = bind.execute(sa.select(tags.c.id, tags.c.user_id, tags.c.name)).all()
    names: dict[tuple[str, str], object] = {(str(user), name): tag_id for tag_id, user, name in rows}
    renamed: dict[str, dict[str, str]] = {}
    for tag_id, user, name in rows:
        new = _name(name)
        if new == name:
            continue
        renamed.setdefault(str(user), {})[name] = new
        del names[(str(user), name)]
        target = names.get((str(user), new))
        if target is None:
            bind.execute(tags.update().where(tags.c.id == tag_id).values(name=new))
            names[(str(user), new)] = tag_id
            continue
        # The new name is another of the person's tags: its entries take that one, once each.
        have = {t for (t,) in bind.execute(sa.select(links.c.transaction_id).where(links.c.tag_id == target)).all()}
        for (transaction_id,) in bind.execute(sa.select(links.c.transaction_id).where(links.c.tag_id == tag_id)).all():
            if transaction_id in have:
                bind.execute(links.delete().where(links.c.tag_id == tag_id, links.c.transaction_id == transaction_id))
            else:
                bind.execute(
                    links.update()
                    .where(links.c.tag_id == tag_id, links.c.transaction_id == transaction_id)
                    .values(tag_id=target)
                )
        bind.execute(tags.delete().where(tags.c.id == tag_id))

    for rule_id, user, kept in bind.execute(sa.select(rules.c.id, rules.c.user_id, rules.c.tags)).all():
        if not kept:
            continue
        new: list[str] = []
        for name in kept:
            name = renamed.get(str(user), {}).get(name) or _name(name)
            if name not in new:
                new.append(name)
        if new != kept:
            bind.execute(rules.update().where(rules.c.id == rule_id).values(tags=new))


def downgrade() -> None:
    pass
