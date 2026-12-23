"""JSON API for the phone apps' own copy of the books (`/api/sync`)."""

from fastapi import APIRouter, Depends, Query

from ..auth.identity import require_authenticated_user
from ..dependencies import Sync
from ..schemas.sync import SyncPage
from ..services.sync import PAGE

router = APIRouter(prefix="/sync", tags=["sync"], dependencies=[Depends(require_authenticated_user)])


@router.get("", response_model=SyncPage)
def changes(
    sync: Sync,
    epoch: str | None = Query(default=None, max_length=32),
    after: int = Query(default=0, ge=0),
    limit: int = Query(default=PAGE, ge=1, le=PAGE),
):
    """What changed in your books after revision `after` of `epoch`; everything when neither is given. Ask again with the
    answer's `epoch` and `revision` while there is `more`, then apply the pages together."""
    return sync.changes(epoch, after, limit)
