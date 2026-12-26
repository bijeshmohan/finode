"""An app stopped working, and the person lets finode know (`docs/developer/reference/observability.md`)."""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response

from ..auth.identity import require_authenticated_user
from ..observability.current import forget_user
from ..ratelimit import AttemptLimiter
from ..schemas.crash import CrashReport

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/crashes", tags=["crashes"])

# An app that crashes each time it opens says so a few times, not all day.
_A_DAY = 20
_sent = AttemptLimiter()


@router.post("", status_code=204, response_class=Response)
def report_crash(report: CrashReport, user_id: UUID = Depends(require_authenticated_user)):
    """Say that an app stopped working. It goes into the server's log, without who sent it, and is kept nowhere else.
    Signing in is asked for only so that nobody else can fill the log."""
    forget_user()
    if _sent.retry_after(str(user_id), _A_DAY, 86_400) is not None:
        raise HTTPException(status_code=429, detail="enough crash reports for today")
    _sent.hit(str(user_id))
    facts = {
        "client.app": report.app,
        "client.version": report.version,
        "client.system": report.system,
        "client.device": report.device,
        "error.type": report.error,
        "exception.stacktrace": "\n".join(report.places),
    }
    logger.error("an app stopped working", extra={k: v for k, v in facts.items() if v is not None})
