"""JSON API for envelopes (`/api/envelopes`): the envelopes themselves, fills and moves, and how an entry is split
across envelopes. The screens read `/api/views/envelopes`, `/api/views/envelope/{envelope_id}` and `/api/views/to-file`."""

from collections.abc import Callable
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from ..auth.identity import require_authenticated_user
from ..dependencies import Envelopes
from ..schemas.account import MergeRequest
from ..schemas.envelope import (
    EnvelopeCreate,
    EnvelopeDeleteResult,
    EnvelopeFillMany,
    EnvelopeInfo,
    EnvelopeMergeResult,
    EnvelopeMoveCreate,
    EnvelopeMoveRead,
    EnvelopeSplitRead,
    EnvelopeSplitWrite,
    EnvelopeUpdate,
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
    """Fill an envelope (no `from_envelope_id`: from Unallocated), move money between two, or take it back to
    Unallocated (no `to_envelope_id`). Taking out more than an envelope holds needs `allow_short`."""
    return _run(envelopes.move, data)


@router.post("/fill", response_model=list[EnvelopeMoveRead], status_code=201)
def fill_many(data: EnvelopeFillMany, envelopes: Envelopes):
    """Fill several envelopes from Unallocated at once: one fill per envelope with an amount."""
    return _run(envelopes.fill_many, data.fills, data.date)


@router.post("/", response_model=EnvelopeInfo, status_code=201)
def create_envelope(data: EnvelopeCreate, envelopes: Envelopes):
    """Add an envelope: a name and an icon (and a colour). It starts empty."""
    return _run(envelopes.create, data)


@router.get("/{envelope_id}", response_model=EnvelopeInfo)
def get_envelope(envelope_id: UUID, envelopes: Envelopes):
    return _run(envelopes.get, envelope_id)


@router.patch("/{envelope_id}", response_model=EnvelopeInfo)
def update_envelope(envelope_id: UUID, data: EnvelopeUpdate, envelopes: Envelopes):
    """Rename an envelope, or change its note, icon or colour (`tint`: null for its icon's own)."""
    return _run(envelopes.update, envelope_id, data)


@router.post("/{envelope_id}/close", response_model=EnvelopeInfo)
def close_envelope(envelope_id: UUID, envelopes: Envelopes):
    """No longer offered; what is in it goes back to Unallocated."""
    return _run(envelopes.close, envelope_id)


@router.post("/{envelope_id}/reopen", response_model=EnvelopeInfo)
def reopen_envelope(envelope_id: UUID, envelopes: Envelopes):
    return _run(envelopes.reopen, envelope_id)


@router.post("/{envelope_id}/merge", response_model=EnvelopeMergeResult)
def merge_envelope(envelope_id: UUID, data: MergeRequest, envelopes: Envelopes, dry_run: bool = False):
    """Make this envelope part of another (`into`, an envelope id): its balance, fills, moves and spending become the
    other's, and this one goes for good. `dry_run=true` changes nothing and tells what would move."""
    return _run(envelopes.merge, envelope_id, data.into, dry_run)


@router.delete("/{envelope_id}", response_model=EnvelopeDeleteResult)
def delete_envelope(envelope_id: UUID, envelopes: Envelopes):
    """Remove an envelope nothing ever went into or out of; one with history is closed instead (`outcome`)."""
    outcome, envelope = _run(envelopes.delete, envelope_id)
    return EnvelopeDeleteResult(outcome=outcome, envelope=envelope)


@router.get("/entries/{transaction_id}", response_model=EnvelopeSplitRead)
def entry_split(transaction_id: UUID, envelopes: Envelopes):
    """How an entry's money that crossed the budget's edge is split across envelopes, and what is in none."""
    return _run(envelopes.split, transaction_id)


@router.put("/entries/{transaction_id}", response_model=EnvelopeSplitRead)
def set_entry_split(transaction_id: UUID, data: EnvelopeSplitWrite, envelopes: Envelopes):
    """Split an entry's money that left the budget across envelopes (or name the envelopes money that came in goes
    back to): its whole split, each part with an amount, together at most what crossed. `[]` takes it off."""
    return _run(envelopes.set_split, transaction_id, data.parts)
