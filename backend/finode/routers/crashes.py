"""An app stopped working, and the person lets finode know (`docs/developer/reference/observability.md`)."""

import logging

from fastapi import APIRouter, HTTPException, Request, Response

from ..observability.current import forget_user
from ..ratelimit import AttemptLimiter, client_address
from ..schemas.crash import CrashReport

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/crashes", tags=["crashes"])

# An app that crashes each time it opens says so a few times, not all day; and nobody fills the log from many addresses.
_A_DAY = 20
_A_DAY_FROM_ALL = 1000
_ALL = "everyone"
_sent = AttemptLimiter()


@router.post("", status_code=204, response_class=Response)
def report_crash(report: CrashReport, request: Request):
    """Say that an app stopped working. It goes into the server's log, without who sent it, and is kept nowhere else. It
    needs no sign-in: the phone apps work without an account."""
    forget_user()
    address = client_address(request)
    limits = ((address, _A_DAY), (_ALL, _A_DAY_FROM_ALL))
    if any(_sent.retry_after(key, most, 86_400) is not None for key, most in limits):
        raise HTTPException(status_code=429, detail="enough crash reports for today")
    for key, _ in limits:
        _sent.hit(key)
    facts = {
        "client.app": report.app,
        "client.version": report.version,
        "client.system": report.system,
        "client.device": report.device,
        "error.type": report.error,
        "exception.stacktrace": "\n".join(report.places),
    }
    logger.error("an app stopped working", extra={k: v for k, v in facts.items() if v is not None})
