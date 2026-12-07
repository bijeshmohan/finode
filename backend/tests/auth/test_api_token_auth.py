"""The native iOS and Android apps sign in through /api/auth/token and then send the Supabase session as a bearer
token: no cookie, no app origin. A bearer token still cannot do what needs the finode app's cookie session."""

from collections.abc import Generator

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlmodel import Session

from finode.auth import flows as auth_flows
from finode.auth import identity as auth
from finode.auth.session import InvalidCredentialsError, SessionTokens
from finode.config import settings
from finode.dependencies import get_db_session
from finode.main import app
from tests.conftest import TEST_USER_ID

TOKENS = SessionTokens("good", "refresh-1", 3600)
PAIR = {"access_token": "good", "refresh_token": "refresh-1", "expires_in": 3600, "token_type": "bearer"}
CREDENTIALS = {"email": "a@b.co", "password": "pw"}


def fake_verify(token: str) -> dict:
    if token == "good":
        return {"sub": str(TEST_USER_ID), "email": "test@example.com"}
    raise HTTPException(status_code=401, detail="invalid authentication token")


def wrong(*args: str) -> SessionTokens:
    raise InvalidCredentialsError()


@pytest.fixture
def raw_client(session: Session, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient]:
    """Real authentication against fake Supabase answers; only the database is replaced."""
    monkeypatch.setattr(auth, "verify_supabase_jwt", fake_verify)
    app.dependency_overrides[get_db_session] = lambda: session
    with TestClient(app, follow_redirects=False) as c:
        yield c
    app.dependency_overrides.clear()


def test_sign_in_answers_the_session_and_sets_no_cookie(raw_client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(auth_flows, "sign_in", lambda email, password: TOKENS)
    response = raw_client.post("/api/auth/token", json=CREDENTIALS)  # no X-Finode, no Origin: a native app
    assert response.status_code == 200 and response.json() == PAIR
    assert "set-cookie" not in response.headers


def test_the_token_reads_and_writes_without_the_app_headers(raw_client: TestClient):
    bearer = {"Authorization": "Bearer good"}
    assert raw_client.get("/api/profile/", headers=bearer).status_code == 200
    assert raw_client.patch("/api/profile/", json={"first_name": "A"}, headers=bearer).status_code == 200


def test_cookie_only_routes_refuse_the_token(raw_client: TestClient):
    response = raw_client.get("/api/assistants/", headers={"Authorization": "Bearer good"})
    assert response.status_code == 401


def test_wrong_password(raw_client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(auth_flows, "sign_in", wrong)
    response = raw_client.post("/api/auth/token", json={**CREDENTIALS, "password": "bad"})
    assert response.status_code == 401
    assert response.json()["detail"]["message"] == "Invalid email or password."


def test_sign_in_shares_the_rate_limit(raw_client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(auth_flows, "sign_in", wrong)
    for _ in range(settings.login_attempts):
        raw_client.post("/api/auth/token", json={**CREDENTIALS, "password": "bad"})
    response = raw_client.post("/api/auth/token", json={**CREDENTIALS, "password": "bad"})
    assert response.status_code == 429 and int(response.headers["Retry-After"]) > 0


def test_refresh_answers_a_new_session(raw_client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(auth_flows, "refresh_session", lambda token: SessionTokens("good", "refresh-2", 3600))
    response = raw_client.post("/api/auth/token/refresh", json={"refresh_token": "refresh-1"})
    assert response.status_code == 200 and response.json()["refresh_token"] == "refresh-2"


def test_a_spent_refresh_token_ends_the_session(raw_client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(auth_flows, "refresh_session", wrong)
    response = raw_client.post("/api/auth/token/refresh", json={"refresh_token": "spent"})
    assert response.status_code == 401 and response.json()["detail"]["code"] == "session-ended"
