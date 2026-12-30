"""The sign-in rules behind `/api/auth`: rate limits, checks and messages, in one place.

Each flow either returns the new session (or nothing) or raises `FlowError` with the message to show, the HTTP
status, and the seconds to wait when it is a rate limit.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from sqlmodel import Session, func, select

from ..config import settings
from ..models.profile import Profile
from ..ratelimit import attempts, minutes
from . import locks, open_signup, two_step
from .reset import PasswordRejectedError, ResetLinkInvalidError, reset_password, send_reset_email, set_password
from .session import (
    AuthUnavailableError,
    EmailNotConfirmedError,
    InvalidCredentialsError,
    SessionTokens,
    end_session,
    refresh_session,
    sign_in,
)
from .signup import (
    EmailAlreadyRegisteredError,
    RateLimitedError,
    SignupRejectedError,
    create_user,
    invite_code_is_valid,
)

logger = logging.getLogger(__name__)

MIN_PASSWORD_LENGTH = 8


@dataclass
class FlowError(Exception):
    message: str
    status_code: int
    retry_after: int | None = None
    # "link-invalid": a spent or expired reset link (the app sends the person to "forgot password").
    # "session-ended": a native app's refresh token no longer works (the app shows its sign-in again).
    # "email-not-confirmed": the password is right but the code emailed at sign-up was never entered (the app asks for it).
    # "code-invalid": that code is wrong or has expired.
    # "code-needed": the password is right and the person has two-step sign-in: a code from their authenticator app is
    # still to be given, with `pending` (which opens nothing else).
    # "code-wrong": that code is wrong or too old.
    code: str | None = None
    pending: str | None = None


def _window() -> float:
    return settings.attempt_window_minutes * 60.0


def _too_many(wait: int, what: str = "attempts") -> FlowError:
    n = minutes(wait)
    return FlowError(f"Too many {what}. Try again in {n} minute{'s' if n != 1 else ''}.", 429, retry_after=wait)


def _unavailable(error: AuthUnavailableError, message: str) -> FlowError:
    """What to tell the person; the log gets which part of the sign-in service failed (in finode's own words)."""
    logger.error("the sign-in service failed: %s", error)
    return FlowError(message, 503)


def _wait(keys: list[str], limit: int) -> int | None:
    waits = [w for w in (attempts.retry_after(k, limit, _window()) for k in keys) if w]
    return max(waits) if waits else None


def password_sign_in(db: Session, client: str, email: str, password: str) -> SessionTokens:
    return _or_ask_for_code(db, check_password(client, email, password))


def _or_ask_for_code(db: Session, tokens: SessionTokens) -> SessionTokens:
    """The session, or FlowError "code-needed". What Supabase says of the person's authenticator app is kept
    (auth/locks.py), which also opens the door again once the owner has taken a lost one off them."""
    if tokens.user_id is not None:
        locks.set_locked(db, tokens.user_id, tokens.needs_code)
    if tokens.needs_code:
        raise FlowError(
            "Enter the code from your authenticator app.", 403, code="code-needed", pending=tokens.access_token
        )
    return tokens


def check_password(client: str, email: str, password: str) -> SessionTokens:
    """Whether the password is the person's. The session it answers is not one to hand out: a code may be missing."""
    keys = [f"login:ip:{client}", f"login:email:{email.strip().lower()}"]
    wait = _wait(keys, settings.login_attempts)
    if wait:
        raise _too_many(wait, "sign-in attempts")
    try:
        tokens = sign_in(email.strip(), password)
    except InvalidCredentialsError:
        for k in keys:
            attempts.hit(k)
        raise FlowError("Invalid email or password.", 401) from None
    except EmailNotConfirmedError:
        # Supabase says so only after the password matched, so this tells a stranger nothing.
        attempts.hit(keys[0])
        if not settings.signup_emails_code:
            raise FlowError("Invalid email or password.", 401) from None
        raise FlowError(
            "Enter the code we emailed you to finish signing up.", 403, code="email-not-confirmed"
        ) from None
    except AuthUnavailableError as e:
        raise _unavailable(e, "Sign-in is currently unavailable. Please try again later.") from None
    attempts.reset(keys[1])
    return tokens


def refresh_sign_in(refresh_token: str) -> SessionTokens:
    """A new session from a refresh token (a native app's). A spent, revoked or unknown token answers 401."""
    try:
        return refresh_session(refresh_token)
    except InvalidCredentialsError:
        raise FlowError("Your session has ended. Please sign in again.", 401, code="session-ended") from None
    except AuthUnavailableError as e:
        raise _unavailable(e, "Sign-in is currently unavailable. Please try again later.") from None


def _give_code(client: str, user_id: UUID, access_token: str, code: str, factor_id: str | None = None) -> SessionTokens:
    """Check a code from the authenticator app being set up (`factor_id`), or else from the one in use."""
    keys = [f"code:ip:{client}", f"code:user:{user_id}"]
    wait = _wait(keys, settings.login_attempts)
    if wait:
        raise _too_many(wait)
    code = "".join(code.split())
    wrong = FlowError("That code is wrong or too old. Enter the one your app shows now.", 400, code="code-wrong")
    if not (code.isascii() and code.isdigit()):
        raise wrong
    try:
        factor_id = factor_id or two_step.app_in_use(access_token)
        if factor_id is None:
            raise FlowError("Please sign in again.", 401, code="session-ended")
        tokens = two_step.give_code(access_token, factor_id, code)
    except two_step.CodeWrongError:
        for k in keys:
            attempts.hit(k)
        raise wrong from None
    except two_step.TooManyCodesError:
        raise FlowError("Too many attempts. Please try again in a few minutes.", 429) from None
    except two_step.SetupExpiredError:
        raise FlowError("That took too long. Start again.", 409, code="start-again") from None
    except InvalidCredentialsError:
        raise FlowError("That took too long. Please sign in again.", 401, code="session-ended") from None
    except AuthUnavailableError as e:
        raise _unavailable(e, "Codes can't be checked right now. Please try again later.") from None
    attempts.reset(keys[1])
    return tokens


def finish_with_code(db: Session, client: str, user_id: UUID, pending: str, code: str) -> SessionTokens:
    """The second step of signing in."""
    tokens = _give_code(client, user_id, pending, code)
    locks.set_locked(db, user_id, True)
    return tokens


def finish_reset_with_code(
    db: Session, client: str, user_id: UUID, pending: str, code: str, password: str, confirm_password: str
) -> SessionTokens:
    """The second step of a forgotten password: the emailed link was good, and only now is the password changed."""
    _check_password(password, confirm_password)
    tokens = finish_with_code(db, client, user_id, pending, code)
    try:
        set_password(tokens.access_token, password)
    except PasswordRejectedError as e:
        raise FlowError(str(e), 400) from None
    except AuthUnavailableError as e:
        raise _unavailable(e, "Could not change the password right now. Please try again later.") from None
    return tokens


def start_two_step(db: Session, user_id: UUID, access_token: str) -> two_step.Setup:
    """A key for the person's authenticator app; nothing changes until `turn_on_two_step` gets a code from it."""
    if locks.is_locked(db, user_id):
        raise FlowError("Two-step sign-in is already on.", 409, code="already-on")
    try:
        return two_step.start(access_token)
    except InvalidCredentialsError:
        raise FlowError("Please sign in again.", 401, code="session-ended") from None
    except two_step.TooManyCodesError:
        raise FlowError("Too many attempts. Please try again in a few minutes.", 429) from None
    except (two_step.CodeWrongError, two_step.SetupExpiredError, AuthUnavailableError) as e:
        logger.error("two-step sign-in could not be started: %s", type(e).__name__)
        raise FlowError("Two-step sign-in can't be turned on right now. Please try again later.", 503) from None


def turn_on_two_step(
    db: Session, client: str, user_id: UUID, access_token: str, factor_id: UUID, code: str
) -> SessionTokens:
    """The first code from the app turns it on. Supabase ends the person's other sessions, which gave none."""
    tokens = _give_code(client, user_id, access_token, code, str(factor_id))
    locks.set_locked(db, user_id, True)
    return tokens


def turn_off_two_step(db: Session, client: str, user_id: UUID, access_token: str, code: str) -> SessionTokens:
    """Takes a code as well: a phone left open must not be enough."""
    tokens = _give_code(client, user_id, access_token, code)
    try:
        factor_id = two_step.app_in_use(tokens.access_token)
        if factor_id is not None:
            two_step.remove(tokens.access_token, factor_id)
    except (InvalidCredentialsError, two_step.TooManyCodesError, two_step.SetupExpiredError, AuthUnavailableError) as e:
        # The code's session is the one to go on with, so it is answered; two-step sign-in is still on.
        logger.error("two-step sign-in could not be turned off: %s", type(e).__name__)
        return tokens
    locks.set_locked(db, user_id, False)
    return tokens


def sign_out_others(access_token: str) -> None:
    """End every other session of the person's at Supabase. Unlike `sign_out` it says when that failed: somebody who
    lost a phone must know."""
    try:
        end_session(access_token, others=True)
    except AuthUnavailableError as e:
        raise _unavailable(e, "Your other devices could not be signed out. Please try again.") from None


def sign_out(access_token: str) -> None:
    """End this one session at Supabase, so a copy of its tokens cannot be renewed. Other devices stay signed in. Never
    fails: whoever signs out is signed out here, and the log says when Supabase did not hear of it."""
    try:
        end_session(access_token)
    except AuthUnavailableError as e:
        logger.warning("a session could not be ended: %s", e)


def native_sign_out(refresh_token: str) -> None:
    """The same for a native app, which gives its refresh token: that works when its access token has run out."""
    try:
        tokens = refresh_session(refresh_token)
    except InvalidCredentialsError:
        return  # it has ended already
    except AuthUnavailableError as e:
        logger.warning("a session could not be ended: %s", e)
        return
    sign_out(tokens.access_token)


def _is_full(db: Session) -> bool:
    if not settings.max_users:
        return False
    return db.exec(select(func.count()).select_from(Profile)).one() >= settings.max_users


def _check_new_account(db: Session, email: str, password: str, confirm_password: str, accepted: bool) -> None:
    if settings.test_notice and not accepted:
        raise FlowError("Please read the notice and tick the box to continue.", 400)
    if _is_full(db):
        whom = "try again later" if settings.signup_open else "ask the person who invited you"
        raise FlowError(f"Registration is full for now: {whom}.", 403)
    if not email or "@" not in email:
        raise FlowError("Enter a valid email address.", 400)
    _check_password(password, confirm_password)


def _check_password(password: str, confirm_password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise FlowError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.", 400)
    if password != confirm_password:
        raise FlowError("Passwords do not match.", 400)


def _signup_attempt(client: str) -> None:
    key = f"signup:ip:{client}"
    wait = attempts.retry_after(key, settings.signup_attempts, _window())
    if wait:
        raise _too_many(wait)
    attempts.hit(key)


def _start_with_code(start: Callable[[str, str], None], email: str, password: str) -> None:
    try:
        start(email, password)
    except SignupRejectedError as e:
        raise FlowError(str(e), 400) from None
    except RateLimitedError:
        raise FlowError("Too many attempts. Please try again in a few minutes.", 429) from None
    except AuthUnavailableError as e:
        raise _unavailable(e, "Sign-up is currently unavailable. Please try again later.") from None


def register_open(db: Session, client: str, email: str, password: str, confirm_password: str, accepted: bool) -> None:
    """Start an account anyone may make: a code is emailed, and `confirm_register` finishes with it. The answer is the
    same when the address already has an account."""
    email = email.strip()
    _signup_attempt(client)
    _check_new_account(db, email, password, confirm_password, accepted)
    _start_with_code(open_signup.start, email, password)


def register_invited(
    db: Session, client: str, email: str, password: str, confirm_password: str, invite_code: str, accepted: bool
) -> None:
    """The same for people with the invite code, which is checked first so nothing reaches Supabase without it."""
    email = email.strip()
    _signup_attempt(client)
    if not invite_code_is_valid(invite_code):
        raise FlowError("Invalid invite code.", 403)
    _check_new_account(db, email, password, confirm_password, accepted)
    _start_with_code(open_signup.start_invited, email, password)


def send_code_again(client: str, email: str) -> None:
    """Email a new sign-up code. Succeeds the same way whether or not an account is waiting for one."""
    email = email.strip()
    keys = [f"signup-code:ip:{client}", f"signup-code:email:{email.lower()}"]
    wait = _wait(keys, settings.signup_attempts)
    if wait:
        raise _too_many(wait)
    if not email or "@" not in email:
        raise FlowError("Enter a valid email address.", 400)
    for k in keys:
        attempts.hit(k)
    try:
        open_signup.send_again(email)
    except RateLimitedError:
        raise FlowError("Wait a minute before asking for another code.", 429) from None
    except AuthUnavailableError as e:
        raise _unavailable(e, "Could not send the email right now. Please try again later.") from None


def confirm_register(client: str, email: str, code: str, password: str) -> SessionTokens:
    """Finish a sign-up with the emailed code: the account keeps the password sent here, and the person is in."""
    email = email.strip()
    keys = [f"signup-confirm:ip:{client}", f"signup-confirm:email:{email.lower()}"]
    wait = _wait(keys, settings.login_attempts)
    if wait:
        raise _too_many(wait)
    _check_password(password, password)
    code = "".join(code.split())
    invalid = FlowError("That code is wrong or has expired.", 400, code="code-invalid")
    if not code:
        raise invalid
    for k in keys:
        attempts.hit(k)
    try:
        tokens = open_signup.confirm(email, code, password)
    except open_signup.CodeInvalidError:
        raise invalid from None
    except PasswordRejectedError as e:
        raise FlowError(str(e), 400) from None
    except RateLimitedError:
        raise FlowError("Too many attempts. Please try again in a few minutes.", 429) from None
    except AuthUnavailableError as e:
        raise _unavailable(e, "Sign-up is currently unavailable. Please try again later.") from None
    attempts.reset(keys[1])
    return tokens


def register(
    db: Session,
    client: str,
    email: str,
    password: str,
    confirm_password: str,
    invite_code: str,
    accepted: bool,
) -> SessionTokens | None:
    """Create the account and sign in, with no check of the address (FINODE_SIGNUP_CONFIRM_EMAIL off). None: the account
    exists but signing in failed ("Please sign in")."""
    email = email.strip()
    _signup_attempt(client)

    # The invite code is checked first so nothing reaches Supabase without it.
    if not invite_code_is_valid(invite_code):
        raise FlowError("Invalid invite code.", 403)
    _check_new_account(db, email, password, confirm_password, accepted)

    try:
        create_user(email, password)
    except EmailAlreadyRegisteredError:
        raise FlowError("An account with this email already exists.", 409) from None
    except SignupRejectedError as e:
        raise FlowError(str(e), 400) from None
    except RateLimitedError:
        raise FlowError("Too many attempts. Please try again later.", 429) from None
    except AuthUnavailableError as e:
        raise _unavailable(e, "Sign-up is currently unavailable. Please try again later.") from None

    try:
        return sign_in(email, password)
    except (InvalidCredentialsError, EmailNotConfirmedError, AuthUnavailableError) as e:
        logger.warning("a new account was made but could not sign in: %s", type(e).__name__)
        return None


def request_reset(client: str, email: str) -> None:
    """Ask for a reset email. Succeeds the same way whether or not the address has an account."""
    email = email.strip()
    keys = [f"reset:ip:{client}", f"reset:email:{email.lower()}"]
    wait = _wait(keys, settings.reset_attempts)
    if wait:
        raise _too_many(wait)
    if not email or "@" not in email:
        raise FlowError("Enter the email address you signed up with.", 400)
    for k in keys:
        attempts.hit(k)
    try:
        send_reset_email(email)
    except AuthUnavailableError as e:
        raise _unavailable(e, "Could not send the email right now. Please try again later.") from None


def finish_reset(db: Session, client: str, token_hash: str, password: str, confirm_password: str) -> SessionTokens:
    key = f"reset-link:ip:{client}"
    wait = attempts.retry_after(key, settings.reset_attempts * 2, _window())
    if wait:
        raise _too_many(wait)
    if len(password) < MIN_PASSWORD_LENGTH:
        raise FlowError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.", 400)
    if password != confirm_password:
        raise FlowError("Passwords do not match.", 400)
    attempts.hit(key)
    try:
        return _or_ask_for_code(db, reset_password(token_hash, password))
    except ResetLinkInvalidError:
        raise FlowError(
            "That link has expired or was already used. Ask for a new one.", 400, code="link-invalid"
        ) from None
    except PasswordRejectedError as e:
        raise FlowError(str(e), 400) from None
    except AuthUnavailableError as e:
        raise _unavailable(e, "Could not change the password right now. Please try again later.") from None
