"""Why finode said no, for the request's log line: the rule that refused, told by its place in the code. The message the
person gets can repeat what they typed, so it is never taken. Read from the error itself, so a new rule is told of
without anyone naming it here."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.responses import Response

from .current import note
from .logs import database_facts, error_name

_PACKAGE = Path(__file__).resolve().parent.parent


def _rule(error: BaseException) -> BaseException:
    """The error a route turned into its answer (`except ValueError as e: raise HTTPException(…) from None`), or the
    answer itself when the route is what refused."""
    found = error
    while isinstance(found, HTTPException) and (before := found.__cause__ or found.__context__) is not None:
        found = before
    return found


def _place(error: BaseException) -> dict[str, str]:
    """The innermost of finode's own functions the error came from."""
    place: dict[str, str] = {}
    step = error.__traceback__
    while step is not None:
        code = step.tb_frame.f_code
        file = Path(code.co_filename)
        if file.is_relative_to(_PACKAGE):
            place = {
                "code.file.path": file.relative_to(_PACKAGE.parent).as_posix(),
                "code.function.name": code.co_qualname,
                "code.line.number": str(step.tb_lineno),
            }
        step = step.tb_next
    return place


def note_refusal(error: BaseException) -> None:
    """Put the rule that refused on the request's line. An address no route answers is nobody's rule."""
    rule = _rule(error)
    if place := _place(rule):
        note(**{"error.type": error_name(rule)}, **place, **database_facts(rule))


def _note_misfit(errors: Sequence[Any]) -> None:
    """What was sent does not have the right shape. The kind of misfit and the field at the top of what was sent, no
    deeper: further down, a name can be one that was typed."""
    first = errors[0]
    named = [part for part in first["loc"][:2] if isinstance(part, str)]
    note(**{"error.type": first["type"], "refused.field": ".".join(named)})


async def refused(request: Request, error: Exception) -> Response:
    if isinstance(error, RequestValidationError):
        _note_misfit(error.errors())
        return await request_validation_exception_handler(request, error)
    if not isinstance(error, HTTPException):
        raise error
    note_refusal(error)
    return await http_exception_handler(request, error)
