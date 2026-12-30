"""What finode answers when Supabase Auth is down, refuses, limits or answers something it never should: every call to
it, one by one, and what the person is told. No failure may pass for a success, and none may be a server error."""

import re
import time
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from finode.auth import flows, identity, locks, oauth, open_signup, reset, session, signup, two_step
from finode.auth.flows import FlowError
from finode.auth.reset import PasswordRejectedError
from finode.auth.session import AuthUnavailableError, InvalidCredentialsError, SessionTokens
from finode.auth.signup import RateLimitedError
from finode.config import settings
from finode.models.lock import Lock
from tests.auth.supabase import CODE, FakeSupabase
from tests.conftest import TEST_USER_ID

TOKENS = {"access_token": "a", "refresh_token": "r", "expires_in": 3600}
SETTINGS = {"mailer_autoconfirm": False, "disable_signup": False}
PASSWORD = "correct horse battery"


@pytest.fixture(autouse=True)
def everything_on(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in (
        ("supabase_url", "https://supabase.test"),
        ("supabase_anon_key", "anon"),
        ("supabase_service_role_key", "service"),
        ("password_reset", True),
        ("open_signup", True),
        ("signup_confirm_email", True),
    ):
        monkeypatch.setattr(settings, name, value)


@pytest.fixture
def supabase(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[tuple[str, str]]]:
    """Make Supabase answer these, in turn: a status and a body (`None` for one that is not JSON, "" for an empty one),
    or an error to raise. Gives the calls it gets."""

    def answering(*answers: Any) -> list[tuple[str, str]]:
        calls: list[tuple[str, str]] = []
        left = list(answers)

        def request(method: str, url: str, **_: Any) -> httpx.Response:
            calls.append((method, url.removeprefix("https://supabase.test/auth/v1")))
            answer = left.pop(0)
            if isinstance(answer, Exception):
                raise answer
            status, body = answer
            if body is None or body == "":
                return httpx.Response(status, content=b"<html>" if body is None else b"")
            return httpx.Response(status, json=body)

        monkeypatch.setattr(httpx, "request", request)
        for method in ("get", "post", "put", "delete"):
            monkeypatch.setattr(httpx, method, lambda url, m=method.upper(), **sent: request(m, url, **sent))
        return calls

    return answering


DOWN = httpx.ConnectError("down")
ODD = (500, {})


@pytest.mark.parametrize(
    "call",
    [
        lambda: session.sign_in("a@b.c", "x"),
        lambda: open_signup.start("a@b.c", PASSWORD),
        lambda: open_signup.start_invited("a@b.c", PASSWORD),
        lambda: open_signup.send_again("a@b.c"),
        lambda: open_signup.confirm("a@b.c", "1", PASSWORD),
        lambda: reset.send_reset_email("a@b.c"),
        lambda: reset.reset_password("link", PASSWORD),
    ],
)
def test_nothing_is_asked_of_a_supabase_that_is_not_set_up(call, supabase, monkeypatch: pytest.MonkeyPatch):
    calls = supabase()
    monkeypatch.setattr(settings, "supabase_url", None)
    monkeypatch.setattr(settings, "supabase_anon_key", None)
    monkeypatch.setattr(settings, "supabase_service_role_key", None)
    with pytest.raises(AuthUnavailableError, match="not configured"):
        call()
    assert calls == []


@pytest.mark.parametrize(
    ("call", "answers", "error"),
    [
        (lambda: session.sign_in("a@b.c", "x"), [ODD], AuthUnavailableError),
        (lambda: session.sign_in("a@b.c", "x"), [(400, None)], InvalidCredentialsError),
        (lambda: session.sign_in("a@b.c", "x"), [(200, {"token": "?"})], AuthUnavailableError),
        (lambda: session.end_session("a"), [ODD], AuthUnavailableError),
        (lambda: signup.delete_user(TEST_USER_ID), [DOWN], AuthUnavailableError),
        (lambda: open_signup.start("a@b.c", PASSWORD), [DOWN], AuthUnavailableError),
        (lambda: open_signup.start("a@b.c", PASSWORD), [(200, None)], AuthUnavailableError),
        (lambda: open_signup.start("a@b.c", PASSWORD), [(200, SETTINGS), DOWN], AuthUnavailableError),
        (lambda: open_signup.start("a@b.c", PASSWORD), [(200, SETTINGS), (429, {})], RateLimitedError),
        (lambda: open_signup.start("a@b.c", PASSWORD), [(200, SETTINGS), (400, None)], AuthUnavailableError),
        (lambda: open_signup.start("a@b.c", PASSWORD), [(200, SETTINGS), ODD], AuthUnavailableError),
        (lambda: open_signup.send_again("a@b.c"), [ODD], AuthUnavailableError),
        (lambda: open_signup.confirm("a@b.c", "1", PASSWORD), [(429, {})], RateLimitedError),
        (lambda: open_signup.confirm("a@b.c", "1", PASSWORD), [ODD], AuthUnavailableError),
        (lambda: open_signup.confirm("a@b.c", "1", PASSWORD), [(200, TOKENS), DOWN], AuthUnavailableError),
        (lambda: open_signup.confirm("a@b.c", "1", PASSWORD), [(200, TOKENS), ODD], AuthUnavailableError),
        (lambda: open_signup.confirm("a@b.c", "1", PASSWORD), [(200, TOKENS), (422, {})], PasswordRejectedError),
        (lambda: reset.send_reset_email("a@b.c"), [DOWN], AuthUnavailableError),
        (lambda: reset.reset_password("link", PASSWORD), [DOWN], AuthUnavailableError),
        (lambda: reset.set_password("a", PASSWORD), [DOWN], AuthUnavailableError),
        (lambda: reset.set_password("a", PASSWORD), [(422, None)], PasswordRejectedError),
        (lambda: reset.set_password("a", PASSWORD), [ODD], AuthUnavailableError),
        (lambda: two_step.app_in_use("a"), [(429, {})], two_step.TooManyCodesError),
        (lambda: two_step.app_in_use("a"), [(401, {})], InvalidCredentialsError),
        (lambda: two_step.app_in_use("a"), [ODD], AuthUnavailableError),
        (lambda: two_step.app_in_use("a"), [(200, None)], AuthUnavailableError),
        (lambda: two_step.start("a"), [(200, {}), (200, {"id": "1"})], AuthUnavailableError),
    ],
)
def test_each_call_says_what_went_wrong(call, answers, error, supabase):
    supabase(*answers)
    with pytest.raises(error):
        call()


def test_a_refusal_with_no_reason_is_not_put_to_the_person(supabase):
    supabase((422, None))
    with pytest.raises(AuthUnavailableError):
        signup.create_user("a@b.c", PASSWORD)


def test_only_a_half_made_authenticator_app_is_taken_away(supabase):
    phone = {"id": "p", "factor_type": "phone", "status": "unverified"}
    calls = supabase(
        (200, {"id": str(TEST_USER_ID), "factors": [phone]}),
        (200, {"id": "f", "totp": {"secret": "JBSWY3DPEHPK3PXP", "uri": "otpauth://totp/finode"}}),
    )
    assert two_step.start("a").factor_id == "f"
    assert ("DELETE", "/factors/p") not in calls


def test_a_phone_is_no_authenticator_app(supabase):
    supabase((200, {"id": str(TEST_USER_ID), "factors": [{"id": "p", "factor_type": "phone", "status": "verified"}]}))
    assert two_step.app_in_use("a") is None


# What the person is told.


def failing(error: Exception) -> Callable[..., Any]:
    def fail(*_: Any, **__: Any) -> Any:
        raise error

    return fail


UNAVAILABLE = AuthUnavailableError("down")


def refused(call: Callable[[], Any]) -> tuple[int, str, str | None]:
    with pytest.raises(FlowError) as e:
        call()
    return e.value.status_code, e.value.message, e.value.code


def test_a_native_session_cannot_be_renewed_now(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(flows, "refresh_session", failing(UNAVAILABLE))
    assert refused(lambda: flows.refresh_sign_in("r"))[0] == 503


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (two_step.TooManyCodesError(), 429, None),
        (InvalidCredentialsError(), 401, "session-ended"),
        (UNAVAILABLE, 503, None),
    ],
)
def test_a_code_that_cannot_be_checked(error, status, code, session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(two_step, "app_in_use", lambda token: "f")
    monkeypatch.setattr(two_step, "give_code", failing(error))
    said = refused(lambda: flows.finish_with_code(session, "ip", TEST_USER_ID, "a", CODE))
    assert (said[0], said[2]) == (status, code)


def test_a_code_of_letters_is_wrong_without_asking(session: Session):
    assert refused(lambda: flows.finish_with_code(session, "ip", TEST_USER_ID, "a", "abc"))[2] == "code-wrong"


def test_a_code_when_the_app_was_taken_off_meanwhile(session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(two_step, "app_in_use", lambda token: None)
    said = refused(lambda: flows.finish_with_code(session, "ip", TEST_USER_ID, "a", CODE))
    assert (said[0], said[2]) == (401, "session-ended")


@pytest.mark.parametrize(("error", "status"), [(PasswordRejectedError("Too easy to guess."), 400), (UNAVAILABLE, 503)])
def test_a_new_password_supabase_will_not_take(error, status, session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(two_step, "app_in_use", lambda token: "f")
    monkeypatch.setattr(two_step, "give_code", lambda *_: SessionTokens("a", "r", 3600))
    monkeypatch.setattr(flows, "set_password", failing(error))
    said = refused(
        lambda: flows.finish_reset_with_code(session, "ip", TEST_USER_ID, "a", CODE, PASSWORD, PASSWORD),
    )
    assert said[0] == status


@pytest.mark.parametrize(("error", "status"), [(InvalidCredentialsError(), 401), (two_step.TooManyCodesError(), 429)])
def test_two_step_sign_in_that_cannot_be_started(error, status, session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(two_step, "start", failing(error))
    assert refused(lambda: flows.start_two_step(session, TEST_USER_ID, "a"))[0] == status


def test_two_step_sign_in_that_cannot_be_turned_off_stays_on(session: Session, monkeypatch: pytest.MonkeyPatch):
    """The code was good, so its session goes on; the person is still asked for one next time."""
    locks.set_locked(session, TEST_USER_ID, True)
    monkeypatch.setattr(two_step, "app_in_use", lambda token: "f")
    monkeypatch.setattr(two_step, "give_code", lambda *_: SessionTokens("a", "r", 3600))
    monkeypatch.setattr(two_step, "remove", failing(UNAVAILABLE))
    assert flows.turn_off_two_step(session, "ip", TEST_USER_ID, "a", CODE).access_token == "a"
    assert locks.is_locked(session, TEST_USER_ID)


def test_two_step_sign_in_already_off_at_supabase_is_off_here_too(session: Session, monkeypatch: pytest.MonkeyPatch):
    locks.set_locked(session, TEST_USER_ID, True)
    apps = iter(["f", None])
    monkeypatch.setattr(two_step, "app_in_use", lambda token: next(apps))
    monkeypatch.setattr(two_step, "give_code", lambda *_: SessionTokens("a", "r", 3600))
    flows.turn_off_two_step(session, "ip", TEST_USER_ID, "a", CODE)
    assert not locks.is_locked(session, TEST_USER_ID)


def test_signing_out_when_supabase_is_down_is_only_logged(monkeypatch: pytest.MonkeyPatch, caplog):
    monkeypatch.setattr(flows, "end_session", failing(UNAVAILABLE))
    flows.sign_out("a")
    assert "could not be ended" in caplog.text


def test_sign_up_too_often_for_supabase(session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(open_signup, "start", failing(RateLimitedError()))
    said = refused(lambda: flows.register_open(session, "ip", "a@b.c", PASSWORD, PASSWORD, True))
    assert said[0] == 429


def test_another_code_needs_an_address_and_a_working_supabase(monkeypatch: pytest.MonkeyPatch):
    assert refused(lambda: flows.send_code_again("ip", "nobody"))[0] == 400
    monkeypatch.setattr(open_signup, "send_again", failing(UNAVAILABLE))
    assert refused(lambda: flows.send_code_again("ip", "a@b.c"))[0] == 503


def test_another_code_too_often(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(open_signup, "send_again", lambda email: None)
    for _ in range(settings.signup_attempts):
        flows.send_code_again("ip", "a@b.c")
    status, said, _ = refused(lambda: flows.send_code_again("ip", "a@b.c"))
    assert status == 429
    assert re.search(r"Try again in \d+ minute", said)


@pytest.mark.parametrize(
    ("error", "status"),
    [(PasswordRejectedError("Too easy to guess."), 400), (RateLimitedError(), 429), (UNAVAILABLE, 503)],
)
def test_an_emailed_code_that_cannot_be_spent(error, status, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(open_signup, "confirm", failing(error))
    assert refused(lambda: flows.confirm_register("ip", "a@b.c", CODE, PASSWORD))[0] == status


def test_an_empty_emailed_code_is_wrong_without_asking(supabase):
    calls = supabase()
    assert refused(lambda: flows.confirm_register("ip", "a@b.c", "  ", PASSWORD))[2] == "code-invalid"
    assert calls == []


def test_two_sign_ins_at_once_both_find_two_step_sign_in_on(session: Session, monkeypatch: pytest.MonkeyPatch):
    commit = session.commit

    def beaten() -> None:
        session.rollback()
        session.add(Lock(user_id=TEST_USER_ID))
        commit()
        raise IntegrityError("insert", {}, Exception("unique"))

    monkeypatch.setattr(session, "commit", beaten)
    locks.set_locked(session, TEST_USER_ID, True)
    assert locks.is_locked(session, TEST_USER_ID)


def test_who_has_no_two_step_sign_in_is_remembered_only_so_far(session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(locks, "_open", {uuid4(): time.monotonic() for _ in range(10_001)})
    assert not locks.is_locked(session, TEST_USER_ID)
    assert list(locks._open) == [TEST_USER_ID]


# The consent page: what Supabase's own OAuth server says of an app that asks to connect.


@pytest.mark.parametrize(
    ("answer", "said"),
    [
        (DOWN, "unreachable"),
        ((401, {}), "has expired: sign in again"),
        ((404, {}), "start again from the app"),
        ((400, {"msg": "No such scope."}), "No such scope."),
        ((400, None), "refused the request"),
        ((200, None), "unexpected response"),
    ],
)
def test_a_consent_supabase_does_not_answer(answer, said, supabase):
    supabase(answer)
    with pytest.raises(oauth.OAuthError, match=said):
        oauth.authorization_details("1", "a")


def test_who_asks_to_connect(supabase):
    supabase((200, {"client": {"id": "c", "name": "Claude", "uri": "https://c.test"}, "scope": "email profile"}))
    asked = oauth.authorization_details("1", "a")
    assert (asked.client_id, asked.client_name, asked.scopes) == ("c", "Claude", ("email", "profile"))
    supabase((200, {"client_id": "c"}))
    assert oauth.authorization_details("1", "a").client_name == "An app"


def test_a_decision_says_where_to_go_next(supabase):
    calls = supabase((200, {"redirect_url": "https://c.test/back"}), (200, ""))
    assert oauth.decide("1", True, "a") == "https://c.test/back"
    assert calls == [("POST", "/oauth/authorizations/1/consent")]
    with pytest.raises(oauth.OAuthError, match="where to go next"):
        oauth.decide("1", False, "a")


def test_disconnecting_an_app_does_not_wait_on_supabase(supabase):
    calls = supabase(DOWN)
    oauth.revoke_grant("c", "a")
    assert calls == [("DELETE", "/user/oauth/grants")]


def test_nothing_to_connect_to_without_supabase(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "supabase_url", None)
    with pytest.raises(oauth.OAuthError, match="not configured"):
        oauth.issuer()


# Tokens, checked against Supabase's published keys.

KEY = ec.generate_private_key(ec.SECP256R1())


def token(key: ec.EllipticCurvePrivateKey = KEY, **changed: Any) -> str:
    now = int(time.time())
    claims = {
        "sub": str(TEST_USER_ID),
        "aud": settings.supabase_audience,
        "iss": "https://supabase.test/auth/v1",
        "exp": now + 60,
        **changed,
    }
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, key, algorithm="ES256")


@pytest.fixture
def keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity, "_jwks_client", None)
    monkeypatch.setattr(jwt.PyJWKClient, "get_signing_key_from_jwt", lambda *_: SimpleNamespace(key=KEY.public_key()))


@pytest.mark.usefixtures("keys")
def test_a_good_token_names_the_person():
    assert identity.person_of(token(email="a@b.c"))[0] == identity.CurrentUser(TEST_USER_ID, "a@b.c")
    first = identity._jwks_client
    identity.verify_supabase_jwt(token())
    assert identity._jwks_client is first, "the keys are fetched once, not per request"


@pytest.mark.usefixtures("keys")
@pytest.mark.parametrize(
    ("bad", "said"),
    [
        (lambda: "not a token", "invalid authentication token"),
        (lambda: jwt.encode({"sub": "x"}, "a secret long enough to sign with", "HS256"), "unsupported"),
        (lambda: token(exp=1), "has expired"),
        (lambda: token(nbf=int(time.time()) + 600), "not active"),
        (lambda: token(aud="anon"), "audience"),
        (lambda: token(iss="https://else.test"), "issuer"),
        (lambda: token(exp=None), "invalid authentication token"),
        (lambda: token(ec.generate_private_key(ec.SECP256R1())), "invalid authentication token"),
        (lambda: token(sub=""), "subject"),
        (lambda: token(sub="not-an-id"), "subject"),
        (lambda: token(client_id="c"), "connected app"),
    ],
)
def test_a_bad_token_is_nobody(bad, said):
    with pytest.raises(HTTPException) as e:
        identity.person_of(bad())
    assert e.value.status_code == 401
    assert said in e.value.detail


def test_nobody_is_recognised_while_the_keys_cannot_be_fetched(monkeypatch: pytest.MonkeyPatch, caplog):
    monkeypatch.setattr(jwt.PyJWKClient, "get_signing_key_from_jwt", failing(jwt.PyJWKClientConnectionError("down")))
    with pytest.raises(HTTPException) as e:
        identity.verify_supabase_jwt(token())
    assert e.value.status_code == 401
    assert "keys cannot be fetched" in caplog.text


def cookies(**kept: str) -> Any:
    return SimpleNamespace(cookies=kept, state=SimpleNamespace())


@pytest.mark.usefixtures("keys")
def test_a_server_without_supabase_says_so(monkeypatch: pytest.MonkeyPatch):
    signed = token()
    monkeypatch.setattr(settings, "supabase_url", None)
    with pytest.raises(HTTPException) as e:
        identity.token_from_cookies(cookies(**{session_cookie(): signed}))
    assert e.value.status_code == 500


def session_cookie() -> str:
    return identity.ACCESS_COOKIE


@pytest.mark.parametrize("error", [InvalidCredentialsError(), UNAVAILABLE])
def test_a_session_that_cannot_be_renewed_is_none(error, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(identity, "refresh_session", failing(error))
    assert identity.token_from_cookies(cookies(**{identity.REFRESH_COOKIE: "r"})) is None


def test_the_code_step_answers_as_it_should(client, monkeypatch: pytest.MonkeyPatch):
    """Over the wire: a wrong code, and a server that is not set up, which is not the person's session having ended."""
    FakeSupabase().install(monkeypatch)
    app = {"X-Finode": "1", "Origin": "http://testserver"}
    monkeypatch.setattr("finode.routers.auth.finish_with_code", failing(FlowError("Wrong.", 400, code="code-wrong")))
    monkeypatch.setattr("finode.routers.auth.person_of", lambda token: (SimpleNamespace(id=UUID(int=1)), {}))
    client.cookies.set("finode_pending", "a")
    answer = client.post("/api/auth/sign-in/code", json={"code": "1"}, headers=app)
    assert (answer.status_code, answer.json()["detail"]["code"]) == (400, "code-wrong")
    monkeypatch.setattr("finode.routers.auth.person_of", failing(HTTPException(500, "supabase url is not configured")))
    assert client.post("/api/auth/sign-in/code", json={"code": "1"}, headers=app).status_code == 500


def test_signing_out_of_a_session_that_is_over_only_clears_the_cookies(client, monkeypatch: pytest.MonkeyPatch):
    FakeSupabase().install(monkeypatch)
    ended: list[str] = []
    monkeypatch.setattr("finode.routers.auth.token_from_cookies", lambda request: None)
    monkeypatch.setattr("finode.routers.auth.end_session", ended.append)
    client.cookies.set(identity.REFRESH_COOKIE, "r")
    answer = client.post("/api/auth/sign-out", headers={"X-Finode": "1", "Origin": "http://testserver"})
    assert answer.status_code == 204 and ended == []
