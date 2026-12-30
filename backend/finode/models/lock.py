"""Who has two-step sign-in on."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime
from sqlmodel import Field, SQLModel

from .utils import utc_now


class Lock(SQLModel, table=True):
    """A row for everyone whose sign-in asks for a code from their authenticator app: finode then takes no session that
    has only given the password. Supabase holds the app's key and checks the codes; this only repeats that it does,
    so that a request needs no question to Supabase (auth/locks.py)."""

    __tablename__ = "locks"

    user_id: UUID = Field(primary_key=True, foreign_key="auth.users.id")
    created: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))
