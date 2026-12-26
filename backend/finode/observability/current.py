"""What finode itself learns about the request being answered, for the request's log line. The middleware
(`requests.py`) starts it; whoever learns something worth a place there writes it here, from any thread or task the
request runs in. It is not put on the trace: that leaves the server, and who asked must not."""

from contextvars import ContextVar
from uuid import UUID

# One shared dict, changed in place: a value set in a worker thread's copy of the context would not come back.
current: ContextVar[dict[str, str] | None] = ContextVar("finode_request", default=None)


def note_user(user_id: UUID) -> None:
    note(**{"user.id": str(user_id)})


def note(**facts: str) -> None:
    """Short words of finode's own ("refused", a tool's name): never what a person typed, nor a message about it."""
    if (known := current.get()) is not None:
        known.update(facts)


def forget_user() -> None:
    """For what is told without a name (a crash report): the request's line would give it one, by the trace id."""
    if (known := current.get()) is not None:
        known.pop("user.id", None)
