"""JSON API for envelopes (`/api/envelopes`): balances and Unallocated, one envelope's register, fills and moves."""

from collections.abc import Callable
from datetime import date
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response

from ..auth.identity import require_authenticated_user
from ..dependencies import Envelopes
from ..schemas.envelope import (
    EnvelopeDetailRead,
    EnvelopeFillMany,
    EnvelopeMoveCreate,
    EnvelopeMoveRead,
    EnvelopeMoveUpdate,
    EnvelopesRead,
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


@router.get("/", response_model=EnvelopesRead)
def list_envelopes(envelopes: Envelopes, as_of: date | None = None):
    """Every envelope with what is in it (short ones first), and Unallocated: counted to today, or to `as_of`."""
    return _run(envelopes.view, as_of)


@router.get("/moves", response_model=list[EnvelopeMoveRead])
def list_moves(envelopes: Envelopes):
    """Every fill and move, oldest first."""
    return envelopes.moves()


@router.post("/moves", response_model=EnvelopeMoveRead, status_code=201)
def create_move(data: EnvelopeMoveCreate, envelopes: Envelopes):
    """Fill an envelope (no `from_category_id`: from Unallocated), move money between two, or take it back to
    Unallocated (no `to_category_id`). Taking out more than an envelope holds needs `allow_short`."""
    return _run(envelopes.move, data)


@router.post("/fill", response_model=list[EnvelopeMoveRead], status_code=201)
def fill_many(data: EnvelopeFillMany, envelopes: Envelopes):
    """Fill several envelopes from Unallocated at once: one fill per envelope with an amount."""
    return _run(envelopes.fill_many, data.fills, data.date)


@router.patch("/moves/{move_id}", response_model=EnvelopeMoveRead)
def update_move(move_id: UUID, data: EnvelopeMoveUpdate, envelopes: Envelopes):
    """Change a fill's or move's day, amount or note."""
    return _run(envelopes.update_move, move_id, data)


@router.delete("/moves/{move_id}", status_code=204)
def delete_move(move_id: UUID, envelopes: Envelopes):
    """Delete a fill or move for good: the money goes back where it came from."""
    _run(envelopes.delete_move, move_id)
    return Response(status_code=204)


@router.get("/{category_id}", response_model=EnvelopeDetailRead)
def get_envelope(category_id: UUID, envelopes: Envelopes, as_of: date | None = None):
    """One envelope and its register, newest first, with what was in it after each line."""
    return _run(envelopes.detail, category_id, as_of)
