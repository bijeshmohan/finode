"""JSON API for the phone apps' own copy of the books (`/api/sync`)."""

from fastapi import APIRouter, Depends, Query

from ..auth.identity import require_authenticated_user
from ..dependencies import Phone, Sync
from ..observability.current import note
from ..oldest_app import refuse_old_apps
from ..schemas.sync import SyncPage, SyncSend, SyncSent
from ..services.sync.sync import PAGE

router = APIRouter(
    prefix="/sync", tags=["sync"], dependencies=[Depends(require_authenticated_user), Depends(refuse_old_apps)]
)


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


@router.post("", response_model=SyncSent)
def send(sent: SyncSend, phone: Phone):
    """Make one change the person made on their phone. Sent again with the same `key`, it is made once and answers the
    same. The answer is 200 whatever became of it: `status` says whether it was made, refused, or overtaken."""
    answer = phone.send(sent)
    note(change=sent.action.do, outcome=answer.status)
    return answer
