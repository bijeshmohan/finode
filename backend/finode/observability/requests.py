"""One log line for each request, named as OpenTelemetry names things, with the trace it belongs to."""

import logging
import re
import time
from typing import Any

from opentelemetry import trace
from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .current import current
from .telemetry import unwatched

logger = logging.getLogger("finode.request")

# The answer says which trace it belongs to, so a person's report can be found in the log.
TRACE_ID_HEADER = "X-Trace-ID"
# The answers somebody guessing passwords or tokens gets: the one time the address they come from is written down.
REFUSED = {401, 403, 429}
# Which of finode's apps asks, and its version ("ios/1.0.0 (12)"): a fault of one version shows only then.
CLIENT_HEADER = "X-Finode-Client"
_CLIENT = re.compile(r"(web|ios|android)/([\w.()+-][\w .()+-]{0,59})", re.ASCII)


def _route(scope: Scope) -> dict[str, str]:
    """The route's pattern ("/api/accounts/{account_id}"), never the address itself. An address no route answers is not
    written down: it can be anything."""
    # FastAPI's own telemetry has the full pattern; `scope["route"]` only the part after its router's prefix.
    known = getattr(scope.get("fastapi.telemetry"), "route", None)
    path = known or ("/mcp" if scope["path"] == "/mcp" else None)
    return {"http.route": path} if path else {}


def _client(scope: Scope) -> dict[str, str]:
    said = _CLIENT.fullmatch(Headers(scope=scope).get(CLIENT_HEADER, ""))
    return {"client.app": said[1], "client.version": said[2]} if said else {}


def trace_header() -> dict[str, str]:
    span = trace.get_current_span().get_span_context()
    return {TRACE_ID_HEADER: trace.format_trace_id(span.trace_id)} if span.is_valid else {}


def server_error(_: Request, _error: Exception) -> PlainTextResponse:
    """The answer to an error nobody expected. It is made outside `RequestLog`, so it adds the trace id itself."""
    return PlainTextResponse("Internal Server Error", status_code=500, headers=trace_header())


class RequestLog:
    """Outermost of finode's own middleware, inside FastAPI's span. Pure ASGI, so a streamed answer (/mcp) passes
    untouched."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        facts: dict[str, str] = {}
        started = time.perf_counter()
        status: int | None = None

        async def with_trace(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message).update(trace_header())
            await send(message)

        def write(answered: int, error: Exception | None = None) -> None:
            if unwatched(scope) and answered < 400:
                return
            line: dict[str, Any] = {
                "http.request.method": scope["method"],
                **_route(scope),
                "http.response.status_code": answered,
                "duration_ms": round((time.perf_counter() - started) * 1000),
                **({"client.address": scope["client"][0]} if answered in REFUSED and scope.get("client") else {}),
                **_client(scope),
                **facts,
            }
            logger.log(logging.ERROR if answered >= 500 else logging.INFO, "request", extra=line, exc_info=error)

        token = current.set(facts)
        try:
            await self.app(scope, receive, with_trace)
        except Exception as error:
            write(500, error)
            error.finode_logged = True  # type: ignore[attr-defined]  # read by logs.AlreadyLogged
            raise
        else:
            write(status or 500)
        finally:
            current.reset(token)
