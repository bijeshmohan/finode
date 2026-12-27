"""Wires the application: routers, middleware and the background work run in the lifespan (see docs/architecture/overview.md)."""

from contextlib import asynccontextmanager

import anyio.to_thread
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.routing import Route

from .auth.session import refreshed_cookies_middleware
from .config import settings
from .framing import NoFraming
from .mcp_server import transport as mcp_transport
from .observability import logs, telemetry
from .observability.refusals import refused
from .observability.requests import RequestLog, server_error
from .repositories.login_gone import LoginGoneError
from .routers import (
    accounts,
    assistants,
    auth,
    categories,
    contacts,
    crashes,
    data,
    entries,
    envelopes,
    health,
    profile,
    settlements,
    sync,
    tags,
    transactions,
    transfers,
    views,
)

logs.configure(settings.log_format, settings.log_level)
# The calls to Supabase: how long signing in waits for it.
HTTPXClientInstrumentor().instrument(tracer_provider=telemetry.tracer_provider, meter_provider=telemetry.meter_provider)


@asynccontextmanager
async def lifespan(_: FastAPI):
    telemetry.start(settings.otlp_endpoint)
    async with mcp_transport.lifespan():
        yield
    await anyio.to_thread.run_sync(telemetry.flush)


app = FastAPI(
    title="finode",
    lifespan=lifespan,
    docs_url="/docs" if settings.api_docs else None,
    redoc_url="/redoc" if settings.api_docs else None,
    openapi_url="/openapi.json" if settings.api_docs else None,
    telemetry={
        "tracer_provider": telemetry.tracer_provider,
        "meter_provider": telemetry.meter_provider,
        "exclude": telemetry.unwatched,
        # finode writes its own (observability/logs.py): FastAPI's would carry an error's message.
        "logs": False,
        # finode sets up the sending itself, so that only what may leave does (observability/telemetry.py).
        "auto_configure": False,
    },
)
# The MCP server for AI assistants (personal access tokens; see finode/mcp_server).
app.router.routes.append(Route("/mcp", endpoint=mcp_transport.MCPEndpoint(), methods=["GET", "POST", "DELETE"]))


@app.get("/.well-known/oauth-protected-resource/mcp", include_in_schema=False)
@app.get("/.well-known/oauth-protected-resource", include_in_schema=False)
def protected_resource(request: Request):
    return mcp_transport.protected_resource_metadata(request.scope)


app.add_exception_handler(Exception, server_error)
app.add_exception_handler(HTTPException, refused)
app.add_exception_handler(RequestValidationError, refused)


@app.exception_handler(LoginGoneError)
def login_gone(_: Request, _error: LoginGoneError):
    return JSONResponse({"detail": "this account was deleted"}, status_code=401)


# The JSON API lives under /api; every other path on the address is the finode app's (the web container, compose.yaml).
for api_router in (
    health,
    auth,
    accounts,
    categories,
    contacts,
    transfers,
    settlements,
    envelopes,
    transactions,
    tags,
    data,
    entries,
    profile,
    sync,
    views,
    crashes,
):
    app.include_router(api_router.router, prefix="/api")
app.include_router(assistants.router, prefix="/api")
app.include_router(assistants.consent_router, prefix="/api")
app.middleware("http")(refreshed_cookies_middleware)
app.add_middleware(NoFraming)
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=5)  # it compresses what the others return
app.add_middleware(RequestLog)  # outermost: it logs all of it
