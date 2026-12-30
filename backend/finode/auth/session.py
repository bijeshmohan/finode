"""The Supabase session: signing in with a password, refreshing, and the HttpOnly cookies that carry it."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
from fastapi import Request, Response

from ..config import settings

ACCESS_COOKIE = "finode_access"
REFRESH_COOKIE = "finode_refresh"
# Held between the password and the code: it opens nothing but the code's own routes.
PENDING_COOKIE = "finode_pending"
PENDING_MAX_AGE = 60 * 10
PENDING_PATH = "/api/auth"
REFRESH_MAX_AGE = 60 * 60 * 24 * 30


class InvalidCredentialsError(Exception): ...


class AuthUnavailableError(Exception): ...


class EmailNotConfirmedError(Exception):
    """The password is right, but the code emailed at sign-up was never entered."""


@dataclass(frozen=True)
class SessionTokens:
    access_token: str
    refresh_token: str
    expires_in: int
    # Whose it is, and whether it has yet to give a code from their authenticator app (auth/two_step.py): said when
    # signing in, None and False when Supabase's answer does not name the person.
    user_id: UUID | None = None
    needs_code: bool = False


def user_factors(user: Any) -> list[dict[str, Any]]:
    """The second steps Supabase lists on a person (`factors`; left out when there are none)."""
    factors = user.get("factors") if isinstance(user, dict) else None
    return [f for f in factors or [] if isinstance(f, dict)]


def error_code(response: httpx.Response) -> str | None:
    """Supabase's own name for a refusal (`error_code`), when it gives one."""
    try:
        body = response.json()
    except ValueError:
        return None
    return body.get("error_code") if isinstance(body, dict) else None


def _token_request(grant_type: str, payload: dict) -> dict:
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise AuthUnavailableError("sign-in is not configured")
    try:
        response = httpx.post(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/token",
            params={"grant_type": grant_type},
            json=payload,
            headers={"apikey": settings.supabase_anon_key},
            timeout=10,
        )
    except httpx.HTTPError:
        raise AuthUnavailableError("sign-in service is unreachable") from None
    if response.status_code == 400 and error_code(response) == "email_not_confirmed":
        raise EmailNotConfirmedError()
    if response.status_code in (400, 401, 403, 422):
        raise InvalidCredentialsError()
    if response.status_code != 200:
        raise AuthUnavailableError("sign-in service returned an unexpected response")
    return response.json()


def to_tokens(data: dict) -> SessionTokens:
    user = data.get("user")
    try:
        return SessionTokens(
            access_token=data["access_token"],
            refresh_token=data["refresh_token"],
            expires_in=int(data.get("expires_in", 3600)),
            user_id=UUID(user["id"]) if user else None,
            needs_code=any(f.get("status") == "verified" for f in user_factors(user)),
        )
    except KeyError, TypeError, ValueError:
        raise AuthUnavailableError("sign-in service returned an unexpected response") from None


def sign_in(email: str, password: str) -> SessionTokens:
    return to_tokens(_token_request("password", {"email": email, "password": password}))


def refresh_session(refresh_token: str) -> SessionTokens:
    return to_tokens(_token_request("refresh_token", {"refresh_token": refresh_token}))


def end_session(access_token: str, *, others: bool = False) -> None:
    """End the session this token belongs to, or the person's `others` (their connected assistants' too): the refresh
    token stops working. An access token runs out by itself (within the hour), since finode checks tokens without asking
    Supabase."""
    try:
        response = httpx.post(
            f"{(settings.supabase_url or '').rstrip('/')}/auth/v1/logout",
            params={"scope": "others" if others else "local"},
            headers={"apikey": settings.supabase_anon_key or "", "Authorization": f"Bearer {access_token}"},
            timeout=5,
        )
    except httpx.HTTPError:
        raise AuthUnavailableError("sign-in service is unreachable") from None
    if others and response.status_code in (401, 403, 404):  # this session is gone, and the others were not touched
        raise AuthUnavailableError("the session that was to end the others has ended")
    # 401, 403 and 404: the session is gone already.
    if response.status_code not in (200, 204, 401, 403, 404):
        raise AuthUnavailableError("sign-in service returned an unexpected response")


def _cookie_options(path: str = "/") -> dict[str, Any]:
    return {"httponly": True, "samesite": "lax", "secure": settings.cookie_secure, "path": path}


def set_pending_cookie(response: Response, access_token: str) -> None:
    response.set_cookie(PENDING_COOKIE, access_token, max_age=PENDING_MAX_AGE, **_cookie_options(PENDING_PATH))


def set_auth_cookies(response: Response, tokens: SessionTokens) -> None:
    options = _cookie_options()
    response.set_cookie(ACCESS_COOKIE, tokens.access_token, max_age=tokens.expires_in, **options)
    response.set_cookie(REFRESH_COOKIE, tokens.refresh_token, max_age=REFRESH_MAX_AGE, **options)
    response.delete_cookie(PENDING_COOKIE, path=PENDING_PATH)


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/")


async def refreshed_cookies_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]):
    """Write the renewed sign-in cookies when this request refreshed an expired session (auth.token_from_cookies)."""
    response = await call_next(request)
    tokens = getattr(request.state, "refreshed_tokens", None)
    if tokens is not None:
        set_auth_cookies(response, tokens)
    return response
