"""Two-step sign-in through Supabase Auth: a code from an authenticator app (TOTP) after the password.

Supabase makes and keeps the app's key and checks the codes. Turning it on, like every code given, answers a new session
marked `aal2`, and ends the person's sessions that never gave one.
"""

from dataclasses import dataclass
from typing import Any

import httpx
import segno

from ..config import settings
from .session import AuthUnavailableError, InvalidCredentialsError, SessionTokens, error_code, to_tokens, user_factors

# What the authenticator app shows above the code.
ISSUER = "finode"


class CodeWrongError(Exception): ...


class TooManyCodesError(Exception): ...


class SetupExpiredError(Exception):
    """The key was made too long ago (Supabase drops one that is never confirmed): start again."""


@dataclass(frozen=True)
class Setup:
    """A new authenticator app that has not given a code yet."""

    factor_id: str
    secret: str
    uri: str
    # The code to scan, as the shape of its dark squares on a grid `qr_size` wide.
    qr_path: str
    qr_size: int


def _call(method: str, path: str, access_token: str, body: dict | None = None) -> dict[str, Any]:
    try:
        response = httpx.request(
            method,
            f"{(settings.supabase_url or '').rstrip('/')}/auth/v1/{path}",
            json=body or ({} if method == "POST" else None),
            headers={"apikey": settings.supabase_anon_key or "", "Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
    except httpx.HTTPError:
        raise AuthUnavailableError("sign-in service is unreachable") from None
    code = error_code(response) if response.status_code >= 400 else None
    if code in ("mfa_verification_failed", "mfa_challenge_expired"):
        raise CodeWrongError()
    if code == "mfa_factor_not_found" or response.status_code == 404:
        raise SetupExpiredError()
    if response.status_code == 429:
        raise TooManyCodesError()
    if response.status_code in (401, 403):
        raise InvalidCredentialsError()
    if response.status_code not in (200, 204):
        raise AuthUnavailableError(f"sign-in service refused two-step sign-in ({response.status_code})")
    try:
        return response.json() if response.content else {}
    except ValueError:
        raise AuthUnavailableError("sign-in service returned an unexpected response") from None


def _square_path(uri: str) -> tuple[str, int]:
    rows = [list(row) for row in segno.make(uri, error="m", micro=False).matrix]
    squares = (f"M{x} {y}h1v1h-1z" for y, row in enumerate(rows) for x, dark in enumerate(row) if dark)
    return "".join(squares), len(rows)


def start(access_token: str) -> Setup:
    """A key for the person's authenticator app. One left over from a try they gave up is removed first: Supabase wants
    each to have a name of its own."""
    for factor in user_factors(_call("GET", "user", access_token)):
        if factor.get("status") != "verified" and factor.get("factor_type") == "totp":
            _call("DELETE", f"factors/{factor['id']}", access_token)
    made = _call(
        "POST", "factors", access_token, {"factor_type": "totp", "friendly_name": "Authenticator app", "issuer": ISSUER}
    )
    try:
        factor_id, secret, uri = str(made["id"]), str(made["totp"]["secret"]), str(made["totp"]["uri"])
    except KeyError, TypeError:
        raise AuthUnavailableError("sign-in service returned an unexpected response") from None
    path, size = _square_path(uri)
    return Setup(factor_id=factor_id, secret=secret, uri=uri, qr_path=path, qr_size=size)


def give_code(access_token: str, factor_id: str, code: str) -> SessionTokens:
    """Check a code: the session that gave it goes on as the one returned."""
    challenge = _call("POST", f"factors/{factor_id}/challenge", access_token)
    return to_tokens(
        _call(
            "POST",
            f"factors/{factor_id}/verify",
            access_token,
            {"challenge_id": str(challenge.get("id")), "code": code},
        )
    )


def app_in_use(access_token: str) -> str | None:
    """The authenticator app the person signs in with, if they have one."""
    for factor in user_factors(_call("GET", "user", access_token)):
        if factor.get("status") == "verified" and factor.get("factor_type") == "totp":
            return str(factor["id"])
    return None


def remove(access_token: str, factor_id: str) -> None:
    _call("DELETE", f"factors/{factor_id}", access_token)
