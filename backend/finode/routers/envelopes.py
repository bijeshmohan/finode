"""JSON API for envelopes (`/api/envelopes`): fills and moves. The screens read `/api/views/envelopes`."""

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from ..auth.identity import require_authenticated_user
from ..dependencies import Envelopes
from ..schemas.envelope import (
    EnvelopeFillMany,
    EnvelopeMoveCreate,
    EnvelopeMoveRead,
)
from ..services.envelope import EnvelopeError

router = APIRouter(
    prefix="/envelopes",
    tags=["envelopes"],
    dependencies=[Depends(require_authenticated_user)],
)


def _run(action: Callable[..., Any], *args: Any):
    """Run an envelope action; its refusals are 400s (something missing is a 404)."""
    try:
        return action(*args)
    except EnvelopeError as e:
        status = 404 if "not found" in str(e) else 400
        raise HTTPException(status_code=status, detail=str(e)) from None


@router.post("/moves", response_model=EnvelopeMoveRead, status_code=201)
def create_move(data: EnvelopeMoveCreate, envelopes: Envelopes):
    """Fill an envelope (no `from_category_id`: from Unallocated), move money between two, or take it back to
    Unallocated (no `to_category_id`). Taking out more than an envelope holds needs `allow_short`."""
    return _run(envelopes.move, data)


@router.post("/fill", response_model=list[EnvelopeMoveRead], status_code=201)
def fill_many(data: EnvelopeFillMany, envelopes: Envelopes):
    """Fill several envelopes from Unallocated at once: one fill per envelope with an amount."""
    return _run(envelopes.fill_many, data.fills, data.date)
