"""JSON API for signing in (`/api/auth`): the finode app's sign-in, sign-up, password reset, sign-out and session.

The session lives in HttpOnly cookies set here; the app's JavaScript never holds a token. Every POST must come from the
app (`auth.check_app_request`). The rules and messages live in `finode/auth/flows.py`.

The native iOS and Android apps cannot use those cookies: `/auth/token` gives them the Supabase session itself, which
they keep in the phone's secure storage and send as a bearer token. A bearer token never does what needs the finode
app's cookie session (`require_cookie_session`).
"""

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from sqlmodel import Session

from ..auth.flows import (
    FlowError,
    confirm_register,
    finish_reset,
    finish_reset_with_code,
    finish_with_code,
    native_sign_out,
    password_sign_in,
    refresh_sign_in,
    register,
    register_invited,
    register_open,
    request_reset,
    send_code_again,
    sign_out_others,
    start_two_step,
    turn_off_two_step,
    turn_on_two_step,
)
from ..auth.flows import sign_out as end_session
from ..auth.identity import CurrentUser, check_app_request, person_of, require_authenticated_user, token_from_cookies
from ..auth.locks import is_locked
from ..auth.session import (
    ACCESS_COOKIE,
    PENDING_COOKIE,
    REFRESH_COOKIE,
    SessionTokens,
    clear_auth_cookies,
    set_auth_cookies,
    set_pending_cookie,
)
from ..clock import local_today
from ..config import settings
from ..dependencies import get_db_session
from ..feedback import feedback_url
from ..ratelimit import client_address
from ..schemas.auth import (
    AuthOptions,
    ForgotPassword,
    ResetPassword,
    ResetPasswordCode,
    SessionRead,
    SignIn,
    SignInCode,
    SignUp,
    SignUpCode,
    SignUpConfirm,
    SignUpResult,
    TokenPair,
    TokenRefresh,
    TokenSignIn,
    TokenSignInCode,
    TokenSignUpResult,
    TwoStepChanged,
    TwoStepConfirm,
    TwoStepRead,
    TwoStepSetup,
)

router = APIRouter(prefix="/auth", tags=["auth"])
from_the_app = [Depends(check_app_request)]


def _refused(e: FlowError) -> HTTPException:
    headers = {"Retry-After": str(e.retry_after)} if e.retry_after else None
    detail = {"message": e.message, "code": e.code}
    if e.pending:
        detail["pending"] = e.pending
    return HTTPException(status_code=e.status_code, detail=detail, headers=headers)


def _refused_in_the_app(e: FlowError) -> JSONResponse:
    """The same for the finode app, whose JavaScript never holds a token: what the code is to be given with goes in a
    cookie."""
    refused = _refused(e)
    detail = {k: v for k, v in cast(dict, refused.detail).items() if k != "pending"}
    response = JSONResponse({"detail": detail}, status_code=refused.status_code, headers=refused.headers)
    if e.pending:
        set_pending_cookie(response, e.pending)
    return response


@router.get("/options", response_model=AuthOptions)
def options():
    """What the sign-in screens offer here: sign-up (by invite, or open to anyone), forgotten password, the test notice; and what the public Privacy
    and Help pages say about who runs it."""
    return AuthOptions(
        signup_enabled=settings.signup_enabled,
        signup_open=settings.signup_open,
        reset_enabled=settings.reset_enabled,
        test_notice=settings.test_notice,
        can_delete_login=settings.can_delete_logins,
        operator_name=settings.operator_name or None,
        support_email=settings.support_email or None,
    )


@router.get("/session", response_model=SessionRead)
def session(user: Annotated[CurrentUser, Depends(require_authenticated_user)]):
    """Who is signed in, and today's date as finode counts it."""
    return SessionRead(
        email=user.email,
        today=local_today(),
        feedback_url=feedback_url(),
        can_delete_login=settings.can_delete_logins,
    )


@router.post("/sign-in", status_code=204, dependencies=from_the_app)
def sign_in(data: SignIn, request: Request, response: Response, db: Annotated[Session, Depends(get_db_session)]):
    """With two-step sign-in it answers 403 `code: code-needed`, and `/auth/sign-in/code` finishes it."""
    try:
        tokens = password_sign_in(db, client_address(request), data.email, data.password)
    except FlowError as e:
        return _refused_in_the_app(e)
    set_auth_cookies(response, tokens)


def _pending(token: str | None) -> tuple[UUID, str]:
    """Whose sign-in waits for a code."""
    try:
        if token:
            return person_of(token)[0].id, token
    except HTTPException as e:
        if e.status_code != 401:
            raise
    raise _refused(FlowError("That took too long. Please sign in again.", 401, code="session-ended"))


@router.post("/sign-in/code", status_code=204, dependencies=from_the_app)
def sign_in_code(
    data: SignInCode, request: Request, response: Response, db: Annotated[Session, Depends(get_db_session)]
):
    """The second step: a wrong code answers `code: code-wrong`; one given too late `session-ended`."""
    user_id, pending = _pending(request.cookies.get(PENDING_COOKIE))
    try:
        tokens = finish_with_code(db, client_address(request), user_id, pending, data.code)
    except FlowError as e:
        raise _refused(e) from None
    set_auth_cookies(response, tokens)


@router.post("/sign-up", status_code=201, response_model=SignUpResult, dependencies=from_the_app)
def sign_up(data: SignUp, request: Request, response: Response, db: Annotated[Session, Depends(get_db_session)]):
    """404 unless sign-up is set up on this server. `check_email` says a code was emailed, which finishes it; where the
    server does not check addresses, an invite code signs the person in at once."""
    if not settings.signup_enabled:
        raise HTTPException(status_code=404, detail="Not Found")
    try:
        if settings.signup_open:
            register_open(db, client_address(request), data.email, data.password, data.confirm_password, data.accept)
            return SignUpResult(signed_in=False, check_email=True)
        if settings.signup_emails_code:
            register_invited(
                db,
                client_address(request),
                data.email,
                data.password,
                data.confirm_password,
                data.invite_code,
                data.accept,
            )
            return SignUpResult(signed_in=False, check_email=True)
        tokens = register(
            db, client_address(request), data.email, data.password, data.confirm_password, data.invite_code, data.accept
        )
    except FlowError as e:
        raise _refused(e) from None
    if tokens is not None:
        set_auth_cookies(response, tokens)
    return SignUpResult(signed_in=tokens is not None)


def _require_emailed_code() -> None:
    if not settings.signup_emails_code:
        raise HTTPException(status_code=404, detail="Not Found")


emailed_code = [Depends(_require_emailed_code)]


def _confirmed(data: SignUpConfirm, request: Request) -> SessionTokens:
    try:
        return confirm_register(client_address(request), data.email, data.code, data.password)
    except FlowError as e:
        raise _refused(e) from None


def _send_code(data: SignUpCode, request: Request) -> None:
    try:
        send_code_again(client_address(request), data.email)
    except FlowError as e:
        raise _refused(e) from None


@router.post("/sign-up/confirm", status_code=204, dependencies=[*from_the_app, *emailed_code])
def sign_up_confirm(data: SignUpConfirm, request: Request, response: Response):
    """Finish a sign-up with the emailed code and sign in. A wrong or expired code answers `code: code-invalid`."""
    set_auth_cookies(response, _confirmed(data, request))


@router.post("/sign-up/code", status_code=202, dependencies=[*from_the_app, *emailed_code])
def sign_up_code(data: SignUpCode, request: Request):
    """Email a new sign-up code. The same answer whether or not an account is waiting for one."""
    _send_code(data, request)


def _require_reset() -> None:
    if not settings.reset_enabled:
        raise HTTPException(status_code=404, detail="Not Found")


@router.post("/forgot", status_code=202, dependencies=[*from_the_app, Depends(_require_reset)])
def forgot(data: ForgotPassword, request: Request):
    """Email a reset link. The same answer whether or not the address has an account."""
    try:
        request_reset(client_address(request), data.email)
    except FlowError as e:
        raise _refused(e) from None


@router.post("/reset", status_code=204, dependencies=[*from_the_app, Depends(_require_reset)])
def reset(data: ResetPassword, request: Request, response: Response, db: Annotated[Session, Depends(get_db_session)]):
    """Set a new password from the emailed link and sign in. A spent or expired link answers `code: link-invalid`. With
    two-step sign-in it answers 403 `code: code-needed`, and `/auth/reset/code` finishes it."""
    try:
        tokens = finish_reset(db, client_address(request), data.token_hash, data.password, data.confirm_password)
    except FlowError as e:
        return _refused_in_the_app(e)
    set_auth_cookies(response, tokens)


@router.post("/reset/code", status_code=204, dependencies=[*from_the_app, Depends(_require_reset)])
def reset_code(
    data: ResetPasswordCode, request: Request, response: Response, db: Annotated[Session, Depends(get_db_session)]
):
    """The new password again, with the code from the authenticator app: only now is it changed."""
    user_id, pending = _pending(request.cookies.get(PENDING_COOKIE))
    try:
        tokens = finish_reset_with_code(
            db, client_address(request), user_id, pending, data.code, data.password, data.confirm_password
        )
    except FlowError as e:
        raise _refused(e) from None
    set_auth_cookies(response, tokens)


@router.post("/sign-out", status_code=204, dependencies=from_the_app)
def sign_out(request: Request, response: Response):
    """Ends the session, here and at Supabase, and clears the cookies."""
    if request.cookies.get(ACCESS_COOKIE) or request.cookies.get(REFRESH_COOKIE):
        token = token_from_cookies(request)
        request.state.refreshed_tokens = None  # renewed only to end it: no new cookies
        if token:
            end_session(token)
    clear_auth_cookies(response)


def _pair(tokens: SessionTokens) -> TokenPair:
    return TokenPair(access_token=tokens.access_token, refresh_token=tokens.refresh_token, expires_in=tokens.expires_in)


@router.post("/token", response_model=TokenPair)
def token(data: TokenSignIn, request: Request, db: Annotated[Session, Depends(get_db_session)]):
    """A native app signs in: the Supabase session to send as `Authorization: Bearer`. Same rules, messages and
    rate limits as the app's sign-in. No cookie is set, and none is read, so the app's origin check does not apply.
    With two-step sign-in it answers 403 `code: code-needed` with `pending`, for `/auth/token/code`."""
    try:
        return _pair(password_sign_in(db, client_address(request), data.email, data.password))
    except FlowError as e:
        raise _refused(e) from None


@router.post("/token/code", response_model=TokenPair)
def token_code(data: TokenSignInCode, request: Request, db: Annotated[Session, Depends(get_db_session)]):
    """`/auth/sign-in/code` for a native app."""
    user_id, pending = _pending(data.pending)
    try:
        return _pair(finish_with_code(db, client_address(request), user_id, pending, data.code))
    except FlowError as e:
        raise _refused(e) from None


Person = Annotated[CurrentUser, Depends(require_authenticated_user)]


def _own_token(request: Request, _: Person) -> str:
    """The person's own session token, for what Supabase must see them do."""
    return request.state.access_token


OwnToken = Annotated[str, Depends(_own_token)]


def _renewed(request: Request, response: Response, tokens: SessionTokens, on: bool) -> TwoStepChanged:
    if request.headers.get("authorization"):
        return TwoStepChanged(on=on, session=_pair(tokens))
    request.state.refreshed_tokens = None  # this session's newest cookies are the ones set here
    set_auth_cookies(response, tokens)
    return TwoStepChanged(on=on)


@router.get("/two-step", response_model=TwoStepRead)
def two_step(user: Person, db: Annotated[Session, Depends(get_db_session)]):
    return TwoStepRead(on=is_locked(db, user.id))


@router.post("/two-step/start", response_model=TwoStepSetup)
def two_step_start(user: Person, own: OwnToken, db: Annotated[Session, Depends(get_db_session)]):
    """A key for an authenticator app. 409 `code: already-on` when one is in use."""
    try:
        setup = start_two_step(db, user.id, own)
    except FlowError as e:
        raise _refused(e) from None
    return TwoStepSetup.model_validate(setup, from_attributes=True)


@router.post("/two-step/on", response_model=TwoStepChanged)
def two_step_on(
    data: TwoStepConfirm,
    user: Person,
    own: OwnToken,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db_session)],
):
    """The app's first code turns two-step sign-in on, and signs the person's other devices out."""
    try:
        tokens = turn_on_two_step(db, client_address(request), user.id, own, data.factor_id, data.code)
    except FlowError as e:
        raise _refused(e) from None
    return _renewed(request, response, tokens, on=True)


@router.post("/two-step/off", response_model=TwoStepChanged)
def two_step_off(
    data: SignInCode,
    user: Person,
    own: OwnToken,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db_session)],
):
    """Takes a code from the app in use. `on` stays true when Supabase could not take the app off."""
    try:
        tokens = turn_off_two_step(db, client_address(request), user.id, own, data.code)
    except FlowError as e:
        raise _refused(e) from None
    return _renewed(request, response, tokens, on=is_locked(db, user.id))


@router.post("/sign-out-others", status_code=204)
def sign_out_everyone_else(own: OwnToken):
    """Sign out the person's other devices, and the assistants they connected by signing in; this one stays. Another
    device's last access token still works until it runs out, within the hour."""
    try:
        sign_out_others(own)
    except FlowError as e:
        raise _refused(e) from None


@router.post("/token/sign-up", status_code=201, response_model=TokenSignUpResult)
def token_sign_up(data: SignUp, request: Request, db: Annotated[Session, Depends(get_db_session)]):
    """A native app signs up: the same flow, rules, messages and rate limit as `/auth/sign-up`, answering
    the new session instead of setting cookies (404 unless sign-up is set up on this server)."""
    if not settings.signup_enabled:
        raise HTTPException(status_code=404, detail="Not Found")
    try:
        if settings.signup_open:
            register_open(db, client_address(request), data.email, data.password, data.confirm_password, data.accept)
            return TokenSignUpResult(signed_in=False, check_email=True)
        if settings.signup_emails_code:
            register_invited(
                db,
                client_address(request),
                data.email,
                data.password,
                data.confirm_password,
                data.invite_code,
                data.accept,
            )
            return TokenSignUpResult(signed_in=False, check_email=True)
        tokens = register(
            db, client_address(request), data.email, data.password, data.confirm_password, data.invite_code, data.accept
        )
    except FlowError as e:
        raise _refused(e) from None
    return TokenSignUpResult(signed_in=tokens is not None, session=_pair(tokens) if tokens is not None else None)


@router.post("/token/sign-up/confirm", response_model=TokenPair, dependencies=emailed_code)
def token_sign_up_confirm(data: SignUpConfirm, request: Request):
    """A native app finishes a sign-up with the emailed code: the new session, as `/auth/token` gives it."""
    return _pair(_confirmed(data, request))


@router.post("/token/sign-up/code", status_code=202, dependencies=emailed_code)
def token_sign_up_code(data: SignUpCode, request: Request):
    """`/auth/sign-up/code` for a native app."""
    _send_code(data, request)


@router.post("/token/refresh", response_model=TokenPair)
def token_refresh(data: TokenRefresh):
    """A fresh session for a native app from its refresh token; 401 `code: session-ended` when it no longer works."""
    try:
        return _pair(refresh_sign_in(data.refresh_token))
    except FlowError as e:
        raise _refused(e) from None


@router.post("/token/sign-out", status_code=204)
def token_sign_out(data: TokenRefresh):
    """A native app signs out: its session ends at Supabase. 204 whether or not it was still going."""
    native_sign_out(data.refresh_token)
