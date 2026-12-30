"""Who has two-step sign-in on, as finode itself keeps it (models/lock.py).

A Supabase token says how its session signed in (`aal2`: with a code too) but not whether the person has two-step
sign-in at all, so without this a stolen password would still open the books of somebody who has. Signing in puts the
row right: Supabase's answer names the person's authenticator app, or none once the owner has taken it off.
"""

import time
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from ..models.lock import Lock

# How long a "no" is remembered, so that not every request asks the database: the longest that a session signed in
# with the password alone still works in another of the server's processes after two-step sign-in is turned on.
REMEMBERED_SECONDS = 60.0
_open: dict[UUID, float] = {}


def forget() -> None:
    _open.clear()


def is_locked(db: Session, user_id: UUID) -> bool:
    now = time.monotonic()
    if _open.get(user_id, 0.0) > now:
        return False
    if db.get(Lock, user_id) is not None:
        return True
    if len(_open) > 10_000:
        _open.clear()
    _open[user_id] = now + REMEMBERED_SECONDS
    return False


def set_locked(db: Session, user_id: UUID, locked: bool) -> None:
    """Commits, when there is anything to change."""
    row = db.get(Lock, user_id)
    if locked and row is None:
        db.add(Lock(user_id=user_id))
        try:
            db.commit()
        except IntegrityError:  # two sign-ins at once
            db.rollback()
    elif not locked and row is not None:
        db.delete(row)
        db.commit()
    _open.pop(user_id, None)


def lets_in(db: Session, user_id: UUID, claims: dict[str, Any]) -> bool:
    """A session that gave a code always; one that gave only the password unless the person has two-step sign-in."""
    return claims.get("aal") == "aal2" or not is_locked(db, user_id)
