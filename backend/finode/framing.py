"""The security headers on every answer of the API. No other site may show finode inside a frame (clickjacking: a hidden
finode page under a decoy button), said in the old header and the current one; no answer is read as another type than it
says; and behind https a browser never comes back over http. Pure ASGI, so a streamed answer (/mcp) passes untouched. The
app's pages get theirs from nginx (frontend/nginx-headers.conf)."""

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .config import settings

HEADERS = [
    (b"x-frame-options", b"DENY"),
    (b"content-security-policy", b"frame-ancestors 'none'"),
    (b"x-content-type-options", b"nosniff"),
]
HTTPS_ONLY = (b"strict-transport-security", b"max-age=31536000")


class NoFraming:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                # Secure cookies are what says that finode is served over https.
                https = [HTTPS_ONLY] if settings.cookie_secure else []
                message["headers"] = [*message.get("headers", []), *HEADERS, *https]
            await send(message)

        await self.app(scope, receive, with_headers)
