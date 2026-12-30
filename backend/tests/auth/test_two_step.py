"""Two-step sign-in: a code from an authenticator app after the password, for the finode app (cookies) and the phones
(bearer). What matters most is what does not open the books any more: the password alone, however it was used."""

from collections.abc import Generator

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from finode.auth import locks
from finode.auth.session import ACCESS_COOKIE, PENDING_COOKIE
from finode.config import settings
from finode.dependencies import get_db_session
from finode.main import app
from finode.models import Lock
from tests.auth.supabase import CODE, EMAIL, PASSWORD, FakeSupabase

APP = {"X-Finode": "1", "Origin": "http://testserver"}
LOGIN = {"email": EMAIL, "password": PASSWORD}


@pytest.fixture
def supabase(monkeypatch: pytest.MonkeyPatch) -> FakeSupabase:
    fake = FakeSupabase()
    fake.install(monkeypatch)
    return fake


@pytest.fixture
def web(session: Session, supabase: FakeSupabase) -> Generator[TestClient]:
    app.dependency_overrides[get_db_session] = lambda: session
    with TestClient(app, headers=APP) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def phone(web: TestClient) -> TestClient:
    """The same server, asked without cookies or the app's headers."""
    return TestClient(app)


def bearer(pair: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {pair['access_token']}"}


def turned_on(phone: TestClient) -> dict:
    """A phone signs in and turns it on; the session it goes on with."""
    pair = phone.post("/api/auth/token", json=LOGIN).json()
    setup = phone.post("/api/auth/two-step/start", headers=bearer(pair)).json()
    done = phone.post(
        "/api/auth/two-step/on", json={"factor_id": setup["factor_id"], "code": CODE}, headers=bearer(pair)
    )
    assert done.status_code == 200 and done.json()["on"]
    return done.json()["session"]


def test_a_phone_turns_it_on(phone: TestClient, supabase: FakeSupabase):
    pair = phone.post("/api/auth/token", json=LOGIN).json()
    assert phone.get("/api/auth/two-step", headers=bearer(pair)).json() == {"on": False}
    setup = phone.post("/api/auth/two-step/start", headers=bearer(pair)).json()
    assert setup["secret"] == "JBSWY3DPEHPK3PXP" and setup["uri"].startswith("otpauth://totp/finode:")
    assert setup["qr_path"].startswith("M0 0h1v1h-1z") and setup["qr_size"] > 20
    assert phone.get("/api/auth/two-step", headers=bearer(pair)).json() == {"on": False}  # not before a code

    wrong = {"factor_id": setup["factor_id"], "code": "000000"}
    refused = phone.post("/api/auth/two-step/on", json=wrong, headers=bearer(pair))
    assert refused.status_code == 400 and refused.json()["detail"]["code"] == "code-wrong"

    done = phone.post("/api/auth/two-step/on", json={**wrong, "code": "123 456"}, headers=bearer(pair)).json()
    assert phone.get("/api/auth/two-step", headers=bearer(done["session"])).json() == {"on": True}
    # The session it was turned on with has a new token; the old one gave no code.
    assert phone.get("/api/profile/", headers=bearer(pair)).status_code == 401


def test_the_password_alone_opens_nothing(phone: TestClient, supabase: FakeSupabase):
    turned_on(phone)
    refused = phone.post("/api/auth/token", json=LOGIN)
    assert refused.status_code == 403 and refused.json()["detail"]["code"] == "code-needed"
    pending = {"Authorization": f"Bearer {refused.json()['detail']['pending']}"}
    # Straight from Supabase, past finode's own sign-in, is no better.
    direct = bearer(supabase.issue())
    for half in (pending, direct):
        assert phone.get("/api/profile/", headers=half).status_code == 401
        assert phone.get("/api/sync", headers=half).status_code == 401
        assert phone.post("/api/auth/two-step/off", json={"code": CODE}, headers=half).status_code == 401
        assert phone.post("/api/auth/two-step/start", headers=half).status_code == 401
        assert phone.post("/api/auth/sign-out-others", headers=half).status_code == 401


def test_the_code_finishes_a_phones_sign_in(phone: TestClient):
    turned_on(phone)
    pending = phone.post("/api/auth/token", json=LOGIN).json()["detail"]["pending"]
    wrong = phone.post("/api/auth/token/code", json={"pending": pending, "code": "111111"})
    assert wrong.status_code == 400 and wrong.json()["detail"]["code"] == "code-wrong"
    pair = phone.post("/api/auth/token/code", json={"pending": pending, "code": CODE})
    assert phone.get("/api/profile/", headers=bearer(pair.json())).status_code == 200
    late = phone.post("/api/auth/token/code", json={"pending": "long-gone", "code": CODE})
    assert late.status_code == 401 and late.json()["detail"]["code"] == "session-ended"


def test_codes_cannot_be_guessed(phone: TestClient, supabase: FakeSupabase):
    turned_on(phone)
    for _ in range(settings.login_attempts):
        pending = phone.post("/api/auth/token", json=LOGIN).json()["detail"]["pending"]  # a fresh one does not help
        assert phone.post("/api/auth/token/code", json={"pending": pending, "code": "111111"}).status_code == 400
    refused = phone.post("/api/auth/token/code", json={"pending": pending, "code": CODE})
    assert refused.status_code == 429 and int(refused.headers["Retry-After"]) > 0


def test_the_app_signs_in_with_cookies_and_never_sees_the_token(web: TestClient, phone: TestClient):
    turned_on(phone)
    asked = web.post("/api/auth/sign-in", json=LOGIN)
    assert asked.status_code == 403 and set(asked.json()["detail"]) == {"message", "code"}
    assert asked.json()["detail"]["code"] == "code-needed"
    (cookie,) = asked.headers.get_list("set-cookie")
    assert cookie.startswith(f"{PENDING_COOKIE}=") and "HttpOnly" in cookie and "Path=/api/auth" in cookie
    assert web.get("/api/auth/session").status_code == 401
    assert web.post("/api/auth/sign-in/code", json={"code": CODE}, headers={"X-Finode": "0"}).status_code == 403
    assert web.post("/api/auth/sign-in/code", json={"code": CODE}).status_code == 204
    assert web.get("/api/auth/session").json()["email"] == EMAIL
    assert PENDING_COOKIE not in web.cookies
    web.cookies.clear()
    assert web.post("/api/auth/sign-in/code", json={"code": CODE}).status_code == 401


def test_the_app_turns_it_on_and_off(web: TestClient, session: Session):
    web.post("/api/auth/sign-in", json=LOGIN)
    before = web.cookies[ACCESS_COOKIE]
    setup = web.post("/api/auth/two-step/start").json()
    on = web.post("/api/auth/two-step/on", json={"factor_id": setup["factor_id"], "code": CODE})
    assert on.json() == {"on": True, "session": None} and web.cookies[ACCESS_COOKIE] != before
    assert web.get("/api/auth/session").status_code == 200
    assert web.post("/api/auth/two-step/start").json()["detail"]["code"] == "already-on"

    assert web.post("/api/auth/two-step/off", json={"code": "000000"}).status_code == 400
    assert web.get("/api/auth/two-step").json() == {"on": True}
    assert web.post("/api/auth/two-step/off", json={"code": CODE}).json() == {"on": False, "session": None}
    assert not session.exec(select(Lock)).all()
    assert web.post("/api/auth/sign-in", json=LOGIN).status_code == 204


def test_a_try_given_up_does_not_stand_in_the_way(phone: TestClient, supabase: FakeSupabase):
    pair = phone.post("/api/auth/token", json=LOGIN).json()
    first = phone.post("/api/auth/two-step/start", headers=bearer(pair)).json()
    again = phone.post("/api/auth/two-step/start", headers=bearer(pair)).json()
    assert len(supabase.factors) == 1
    gone = phone.post(
        "/api/auth/two-step/on", json={"factor_id": first["factor_id"], "code": CODE}, headers=bearer(pair)
    )
    assert gone.status_code == 409 and gone.json()["detail"]["code"] == "start-again"
    assert phone.post(
        "/api/auth/two-step/on", json={"factor_id": again["factor_id"], "code": CODE}, headers=bearer(pair)
    ).json()["on"]


def test_the_owner_takes_a_lost_app_off_in_supabase(phone: TestClient, supabase: FakeSupabase, session: Session):
    turned_on(phone)
    supabase.factors.clear()
    pair = phone.post("/api/auth/token", json=LOGIN)
    assert pair.status_code == 200 and not session.exec(select(Lock)).all()
    assert phone.get("/api/profile/", headers=bearer(pair.json())).status_code == 200


def test_a_forgotten_password_needs_the_code_too(
    web: TestClient, phone: TestClient, supabase: FakeSupabase, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "password_reset", True)
    turned_on(phone)
    new = {"password": "a new password", "confirm_password": "a new password"}
    asked = web.post("/api/auth/reset", json={"token_hash": "emailed", **new})
    assert asked.status_code == 403 and asked.json()["detail"]["code"] == "code-needed"
    assert supabase.password == PASSWORD
    assert web.post("/api/auth/reset/code", json={"code": "000000", **new}).status_code == 400
    assert supabase.password == PASSWORD
    assert web.post("/api/auth/reset/code", json={"code": CODE, **new}).status_code == 204
    assert supabase.password == "a new password" and web.get("/api/auth/session").status_code == 200


def test_a_forgotten_password_without_two_step_changes_at_once(
    web: TestClient, supabase: FakeSupabase, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "password_reset", True)
    new = {"password": "a new password", "confirm_password": "a new password"}
    assert web.post("/api/auth/reset", json={"token_hash": "emailed", **new}).status_code == 204
    assert supabase.password == "a new password"


def test_the_other_devices_are_signed_out(phone: TestClient, web: TestClient, supabase: FakeSupabase):
    lost = phone.post("/api/auth/token", json=LOGIN).json()
    web.post("/api/auth/sign-in", json=LOGIN)
    assert web.post("/api/auth/sign-out-others").status_code == 204
    ended = phone.post("/api/auth/token/refresh", json={"refresh_token": lost["refresh_token"]})
    assert ended.status_code == 401 and ended.json()["detail"]["code"] == "session-ended"
    assert len(supabase.sessions) == 1 and web.get("/api/auth/session").status_code == 200


def test_signing_the_others_out_says_when_it_failed(web: TestClient, supabase: FakeSupabase):
    web.post("/api/auth/sign-in", json=LOGIN)
    supabase.down = True
    assert web.post("/api/auth/sign-out-others").status_code == 503
    supabase.down = False
    supabase.sessions.clear()  # this one was ended from another device: nothing was done for it
    assert web.post("/api/auth/sign-out-others").status_code == 503


def test_erasing_the_books_leaves_it_on(web: TestClient, phone: TestClient, session: Session):
    turned_on(phone)
    web.post("/api/auth/sign-in", json=LOGIN)
    web.post("/api/auth/sign-in/code", json={"code": CODE})
    assert web.post("/api/erase", json={"confirm": EMAIL}).status_code == 204
    assert session.exec(select(Lock)).all()


def test_the_password_still_confirms_a_restore(phone: TestClient):
    """Restoring over books takes the password, which a phone with two-step sign-in can give."""
    pair = turned_on(phone)
    file = phone.get("/api/backup", headers=bearer(pair)).content
    done = phone.post(
        "/api/restore",
        files={"file": ("b.json", file)},
        data={"password": PASSWORD},
        headers=bearer(pair),
    )
    assert done.status_code == 200


def test_another_process_hears_of_it_within_a_minute(
    phone: TestClient, session: Session, supabase: FakeSupabase, monkeypatch: pytest.MonkeyPatch
):
    now = [0.0]
    monkeypatch.setattr(locks.time, "monotonic", lambda: now[0])
    half = bearer(supabase.issue())
    assert phone.get("/api/profile/", headers=half).status_code == 200
    remembered = dict(locks._open)
    turned_on(phone)
    locks._open.update(remembered)  # as in a process that did not see it
    assert phone.get("/api/profile/", headers=half).status_code == 200
    now[0] = locks.REMEMBERED_SECONDS + 1
    assert phone.get("/api/profile/", headers=half).status_code == 401


def test_supabase_out_of_reach_is_said(phone: TestClient, supabase: FakeSupabase):
    pair = phone.post("/api/auth/token", json=LOGIN).json()
    supabase.down = True
    assert phone.post("/api/auth/two-step/start", headers=bearer(pair)).status_code == 503
    with pytest.raises(httpx.ConnectError):
        supabase.request("GET", "user", headers={})
