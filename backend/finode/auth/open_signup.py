"""Sign-up for anyone, through Supabase Auth: the person proves the address is theirs with a code emailed to them.

Supabase's "Confirm signup" template must show the code (`{{ .Token }}`). Until the code is entered nobody can sign in
to the account. Supabase keeps the password of whoever typed the address first, which may not be its owner, so entering
the code also sets the password its owner chose.
"""

import logging

import httpx

from ..config import settings
from .reset import PasswordRejectedError, _headers, _url
from .session import AuthUnavailableError, SessionTokens, _to_tokens, error_code
from .signup import RateLimitedError, SignupRejectedError

logger = logging.getLogger(__name__)


class CodeInvalidError(Exception):
    """The code is wrong, was used already or has expired."""


def _post(path: str, body: dict) -> httpx.Response:
    try:
        return httpx.post(_url(path), json=body, headers=_headers(), timeout=10)
    except httpx.HTTPError:
        raise AuthUnavailableError("the sign-in service is unreachable") from None


def _message(response: httpx.Response) -> str | None:
    try:
        body = response.json()
    except ValueError:
        return None
    return body.get("msg") or body.get("message")


def _check_supabase_confirms() -> None:
    """Refuse when Supabase would let people in without a code: an address nobody checked is worse than no sign-up."""
    try:
        response = httpx.get(_url("settings"), headers=_headers(), timeout=10)
        offered = response.json() if response.status_code == 200 else {}
    except httpx.HTTPError, ValueError:
        raise AuthUnavailableError("the sign-in service is unreachable") from None
    if offered.get("mailer_autoconfirm") is not False or offered.get("disable_signup") is not False:
        logger.error('Open sign-up needs "Allow new users to sign up" and "Confirm email" switched on in Supabase.')
        raise AuthUnavailableError("sign-up is not set up in the sign-in service")


def start(email: str, password: str) -> None:
    """Make the account, not yet usable, and have the code emailed. An address that already has an account answers the
    same way (Supabase sends it nothing), so nobody learns who uses finode."""
    if not settings.signup_open:
        raise AuthUnavailableError("sign-up is not configured")
    _check_supabase_confirms()
    response = _post("signup", {"email": email, "password": password})
    if response.status_code == 200:
        return
    if response.status_code == 429:
        raise RateLimitedError()
    message = _message(response)
    if response.status_code in (400, 422) and message:
        raise SignupRejectedError(message)
    raise AuthUnavailableError("the sign-in service returned an unexpected response")


def send_again(email: str) -> None:
    """Email a new code. Quiet when the address has no account waiting for one."""
    if not settings.signup_open:
        raise AuthUnavailableError("sign-up is not configured")
    response = _post("resend", {"type": "signup", "email": email})
    if response.status_code == 429:
        raise RateLimitedError()
    if response.status_code != 200:
        raise AuthUnavailableError("the sign-in service returned an unexpected response")


def confirm(email: str, code: str, password: str) -> SessionTokens:
    """Spend the emailed code, make the password the one typed with it, and return the new session."""
    if not settings.signup_open:
        raise AuthUnavailableError("sign-up is not configured")
    verified = _post("verify", {"type": "signup", "email": email, "token": code})
    if verified.status_code == 429:
        raise RateLimitedError()
    if verified.status_code in (400, 401, 403, 404, 410, 422):
        raise CodeInvalidError()
    if verified.status_code != 200:
        raise AuthUnavailableError("the sign-in service returned an unexpected response")
    tokens = _to_tokens(verified.json())
    try:
        changed = httpx.put(
            _url("user"), json={"password": password}, headers=_headers(tokens.access_token), timeout=10
        )
    except httpx.HTTPError:
        raise AuthUnavailableError("the sign-in service is unreachable") from None
    if changed.status_code == 200 or error_code(changed) == "same_password":
        return tokens
    if changed.status_code in (400, 422):
        raise PasswordRejectedError(_message(changed) or "That password was not accepted.")
    raise AuthUnavailableError("the sign-in service returned an unexpected response")
