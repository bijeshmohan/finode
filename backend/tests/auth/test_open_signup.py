"""Sign-up open to anyone (FINODE_OPEN_SIGNUP): no invite code, a code emailed by Supabase, and nobody in without it."""

import httpx
import pytest

from finode.auth import open_signup, session, signup
from finode.auth.session import ACCESS_COOKIE
from finode.config import Settings, settings
from finode.models.profile import Profile
from tests.auth.test_api_auth import APP

EMAIL, PASSWORD = "new@example.com", "correct horse"
FORM = {"email": EMAIL, "password": PASSWORD, "confirm_password": PASSWORD}
TOKENS = {"access_token": "new-access", "refresh_token": "new-refresh", "expires_in": 3600}
CONFIRMS = {"mailer_autoconfirm": False, "disable_signup": False}


class Supabase:
    """Stands in for Supabase Auth: records what is sent and answers what the test set."""

    def __init__(self, monkeypatch):
        self.calls = []
        self.answers = {
            "settings": (200, CONFIRMS),
            "signup": (200, {"id": "x"}),
            "admin/users": (200, {"id": "x"}),
            "resend": (200, {}),
            "verify": (200, TOKENS),
            "user": (200, {}),
            "token": (400, {"error_code": "email_not_confirmed", "msg": "Email not confirmed"}),
        }

        def answer(url, json=None, headers=None, timeout=None, params=None):
            path = url.removeprefix("https://proj.supabase.co/auth/v1/")
            self.calls.append((path, json, headers))
            status, body = self.answers[path]
            return httpx.Response(status, json=body)

        for module in (open_signup, session, signup):
            for method in ("get", "post", "put"):
                monkeypatch.setattr(module.httpx, method, answer)

    def paths(self):
        return [path for path, _, _ in self.calls]


@pytest.fixture
def supabase(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "https://proj.supabase.co")
    monkeypatch.setattr(settings, "supabase_anon_key", "anon-key")
    monkeypatch.setattr(settings, "open_signup", True)
    return Supabase(monkeypatch)


def sign_up(client, **changes):
    return client.post("/api/auth/sign-up", json={**FORM, **changes}, headers=APP)


def confirm(client, code="123456", password=PASSWORD):
    return client.post(
        "/api/auth/sign-up/confirm", json={"email": EMAIL, "code": code, "password": password}, headers=APP
    )


def test_it_is_off_until_switched_on(client):
    assert Settings(_env_file=None).signup_open is False
    assert Settings(_env_file=None, open_signup=True).signup_open is False, "it needs Supabase"
    assert sign_up(client).status_code == 404 and confirm(client).status_code == 404
    for path in ("sign-up/code", "token/sign-up/code", "token/sign-up/confirm"):
        assert client.post(f"/api/auth/{path}", json={"email": EMAIL}, headers=APP).status_code == 404
    assert client.get("/api/auth/options").json()["signup_open"] is False


def test_signing_up_emails_a_code_and_signs_nobody_in(client, supabase):
    options = client.get("/api/auth/options").json()
    assert options["signup_enabled"] and options["signup_open"]
    done = sign_up(client)
    assert done.status_code == 201 and done.json() == {"signed_in": False, "check_email": True}
    assert "set-cookie" not in done.headers
    assert supabase.calls[-1][:2] == ("signup", {"email": EMAIL, "password": PASSWORD})
    native = client.post("/api/auth/token/sign-up", json=FORM)
    assert native.status_code == 201 and native.json() == {"signed_in": False, "session": None, "check_email": True}


@pytest.mark.parametrize("wrong", [{"mailer_autoconfirm": True}, {"disable_signup": True}])
def test_it_refuses_when_supabase_would_not_check_the_address(client, supabase, wrong):
    supabase.answers["settings"] = (200, {**CONFIRMS, **wrong})
    assert sign_up(client).status_code == 503
    assert "signup" not in supabase.paths(), "no account is made"


def test_the_code_signs_in_and_sets_the_password_typed_with_it(client, supabase):
    done = confirm(client, code=" 123 456 ")
    assert done.status_code == 204
    assert any(c.startswith(f"{ACCESS_COOKIE}=new-access") for c in done.headers.get_list("set-cookie"))
    verify, change = supabase.calls
    assert verify[:2] == ("verify", {"type": "signup", "email": EMAIL, "token": "123456"})
    # Whoever typed the address first may not be its owner: their password must not survive.
    assert change[:2] == ("user", {"password": PASSWORD}) and change[2]["Authorization"] == "Bearer new-access"


def test_a_native_app_gets_the_session(client, supabase):
    supabase.answers["user"] = (422, {"error_code": "same_password", "msg": "New password should be different"})
    done = client.post("/api/auth/token/sign-up/confirm", json={"email": EMAIL, "code": "1", "password": PASSWORD})
    assert done.status_code == 200 and done.json()["access_token"] == "new-access"
    assert "set-cookie" not in done.headers


def test_a_wrong_code_is_said_in_words_and_tries_run_out(client, supabase, monkeypatch):
    monkeypatch.setattr(settings, "login_attempts", 2)
    supabase.answers["verify"] = (403, {"error_code": "otp_expired", "msg": "Token has expired or is invalid"})
    for _ in range(2):
        refused = confirm(client)
        assert refused.status_code == 400 and refused.json()["detail"]["code"] == "code-invalid"
        assert "set-cookie" not in refused.headers
    assert confirm(client).status_code == 429


def test_asking_for_another_code(client, supabase):
    for path, headers in (("sign-up/code", APP), ("token/sign-up/code", {})):
        assert client.post(f"/api/auth/{path}", json={"email": EMAIL}, headers=headers).status_code == 202
    assert supabase.calls[-1][:2] == ("resend", {"type": "signup", "email": EMAIL})
    supabase.answers["resend"] = (429, {"error_code": "over_email_send_rate_limit"})
    too_soon = client.post("/api/auth/sign-up/code", json={"email": EMAIL}, headers=APP)
    assert too_soon.status_code == 429 and "Wait a minute" in too_soon.text


def test_signing_in_before_the_code_asks_for_it(client, supabase, monkeypatch):
    body = {"email": EMAIL, "password": PASSWORD}
    waiting = client.post("/api/auth/token", json=body)
    assert waiting.status_code == 403 and waiting.json()["detail"]["code"] == "email-not-confirmed"
    monkeypatch.setattr(settings, "open_signup", False)
    assert client.post("/api/auth/token", json=body).status_code == 401, "nowhere to enter a code"


def test_the_rules_and_the_limit_on_people_still_hold(client, supabase, session, monkeypatch):
    from uuid import uuid4

    assert sign_up(client, email="nope").status_code == 400
    assert sign_up(client, password="short", confirm_password="short").status_code == 400
    assert sign_up(client, confirm_password="another one").status_code == 400
    session.add(Profile(user_id=uuid4()))
    session.commit()
    monkeypatch.setattr(settings, "max_users", 1)
    full = sign_up(client)
    assert full.status_code == 403 and "Registration is full" in full.text and "invited" not in full.text
    assert "signup" not in supabase.paths()


def test_supabases_refusal_of_a_password_is_said_in_words(client, supabase):
    supabase.answers["signup"] = (422, {"error_code": "weak_password", "msg": "Password is too common."})
    refused = sign_up(client)
    assert refused.status_code == 400 and "too common" in refused.text


# ---- by invite, with the emailed code as well -------------------------------------------------------------------

INVITE = "a-long-enough-invite-code"


@pytest.fixture
def invited(supabase, monkeypatch):
    monkeypatch.setattr(settings, "open_signup", False)
    monkeypatch.setattr(settings, "signup_code", INVITE)
    monkeypatch.setattr(settings, "signup_confirm_email", True)
    monkeypatch.setattr(settings, "supabase_service_role_key", "sb_secret_test_key")
    supabase.answers["settings"] = (200, {**CONFIRMS, "disable_signup": True})
    return supabase


def test_an_invite_is_checked_by_email_unless_switched_off():
    assert Settings(_env_file=None).signup_confirm_email is True


@pytest.mark.parametrize("path", ["sign-up", "token/sign-up"])
def test_an_invited_person_gets_a_code_too(client, invited, path):
    options = client.get("/api/auth/options").json()
    assert options["signup_enabled"] and not options["signup_open"], "the invite code is still asked for"
    done = client.post(f"/api/auth/{path}", json={**FORM, "invite_code": INVITE}, headers=APP)
    assert done.status_code == 201 and done.json()["check_email"] and not done.json()["signed_in"]
    assert "set-cookie" not in done.headers
    made = next(body for called, body, _ in invited.calls if called == "admin/users")
    assert made == {"email": EMAIL, "password": PASSWORD, "email_confirm": False}
    assert invited.calls[-1][:2] == ("resend", {"type": "signup", "email": EMAIL})
    assert confirm(client).status_code == 204


def test_without_the_invite_code_nothing_reaches_supabase(client, invited):
    for code in ("", "wrong"):
        assert sign_up(client, invite_code=code).status_code == 403
    assert invited.calls == []


def test_an_address_with_an_account_answers_the_same(client, invited):
    invited.answers["admin/users"] = (422, {"error_code": "email_exists", "msg": "already registered"})
    done = sign_up(client, invite_code=INVITE)
    assert done.status_code == 201 and done.json() == {"signed_in": False, "check_email": True}
    assert invited.paths()[-1] == "resend", "one still waiting for its code gets a new one"


@pytest.mark.parametrize("wrong", [{"mailer_autoconfirm": True}, {"disable_signup": False}])
def test_an_invite_refuses_when_supabase_has_another_door(client, invited, wrong):
    invited.answers["settings"] = (200, {**CONFIRMS, "disable_signup": True, **wrong})
    assert sign_up(client, invite_code=INVITE).status_code == 503
    assert "admin/users" not in invited.paths()
