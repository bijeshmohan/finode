"""Supabase Auth as far as two-step sign-in needs it, kept in memory: one person, their sessions and their
authenticator app. It refuses what the real one refuses (github.com/supabase/auth, internal/api/mfa.go and user.go)."""

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException

from finode.auth import identity
from finode.config import settings
from tests.conftest import TEST_USER_ID

EMAIL, PASSWORD, CODE = "asha@example.com", "correct horse", "123456"


@dataclass
class FakeSupabase:
    password: str = PASSWORD
    # access token -> its session; session -> aal
    tokens: dict[str, str] = field(default_factory=dict)
    refresh: dict[str, str] = field(default_factory=dict)
    sessions: dict[str, str] = field(default_factory=dict)
    factors: list[dict[str, Any]] = field(default_factory=list)
    challenges: set[str] = field(default_factory=set)
    links: set[str] = field(default_factory=lambda: {"emailed"})
    down: bool = False

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(settings, "supabase_url", "https://supabase.test")
        monkeypatch.setattr(settings, "supabase_anon_key", "anon")
        monkeypatch.setattr(identity, "verify_supabase_jwt", self.verify)
        monkeypatch.setattr(httpx, "request", self.request)
        for method in ("get", "post", "put", "delete"):
            monkeypatch.setattr(httpx, method, lambda url, m=method.upper(), **sent: self.request(m, url, **sent))

    def verify(self, token: str) -> dict[str, Any]:
        """The token itself: good until it runs out, whatever became of its session."""
        if token not in self.tokens:
            raise HTTPException(status_code=401, detail="invalid authentication token")
        return {"sub": str(TEST_USER_ID), "email": EMAIL, "aal": token.partition("-")[0]}

    def _user(self) -> dict[str, Any]:
        return {"id": str(TEST_USER_ID), "email": EMAIL, **({"factors": self.factors} if self.factors else {})}

    def issue(self, session: str | None = None, aal: str = "aal1") -> dict[str, Any]:
        session = session or str(uuid4())
        self.sessions[session] = aal
        access, refresh = f"{aal}-{uuid4()}", f"r-{uuid4()}"
        self.tokens[access] = session
        self.refresh = {r: s for r, s in self.refresh.items() if s != session} | {refresh: session}
        return {"access_token": access, "refresh_token": refresh, "expires_in": 3600, "user": self._user()}

    def _end(self, gone: set[str]) -> None:
        self.sessions = {s: a for s, a in self.sessions.items() if s not in gone}
        self.refresh = {r: s for r, s in self.refresh.items() if s not in gone}

    def request(self, method: str, url: str, **sent: Any) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("down")
        path = url.removeprefix("https://supabase.test/auth/v1/")
        status, body = self.answer(method, path, sent.get("json") or {}, sent.get("params") or {}, sent["headers"])
        return httpx.Response(status, json=body)

    def answer(self, method: str, path: str, body: dict, params: dict, headers: dict) -> tuple[int, dict[str, Any]]:
        if path == "token" and params["grant_type"] == "password":
            right = body == {"email": EMAIL, "password": self.password}
            return (200, self.issue()) if right else (400, {"error_code": "invalid_credentials"})
        if path == "token":
            session = self.refresh.get(body["refresh_token"])
            if session is None:
                return 400, {"error_code": "refresh_token_not_found"}
            return 200, self.issue(session, self.sessions[session])
        if path == "verify":
            if body["token_hash"] not in self.links:
                return 403, {"error_code": "otp_expired"}
            self.links.remove(body["token_hash"])
            return 200, self.issue()
        session = self.tokens.get(headers["Authorization"].removeprefix("Bearer "))
        if session is None or session not in self.sessions:
            return 403, {"error_code": "session_not_found"}
        aal = self.sessions[session]
        verified = [f for f in self.factors if f["status"] == "verified"]
        if path == "logout":
            others = set(self.sessions) - {session}
            self._end(others if params["scope"] == "others" else {session})
            return 204, {}
        if path == "user" and method == "GET":
            return 200, self._user()
        if path == "user":
            if verified and aal != "aal2":
                return 401, {"error_code": "insufficient_aal"}
            self.password = body["password"]
            return 200, self._user()
        if path == "factors":
            if any(f["friendly_name"] == body["friendly_name"] for f in self.factors):
                return 422, {"error_code": "mfa_factor_name_conflict"}
            factor = {"id": str(uuid4()), "factor_type": "totp", "friendly_name": body["friendly_name"]}
            self.factors.append({**factor, "status": "unverified"})
            uri = f"otpauth://totp/{body['issuer']}:{EMAIL}?secret=JBSWY3DPEHPK3PXP&issuer={body['issuer']}"
            return 200, {"id": factor["id"], "totp": {"secret": "JBSWY3DPEHPK3PXP", "uri": uri, "qr_code": "<svg/>"}}
        _, factor_id, *rest = path.split("/")
        factor = next((f for f in self.factors if f["id"] == factor_id), None)
        if factor is None:
            return 404, {"error_code": "mfa_factor_not_found"}
        if method == "DELETE":
            if factor["status"] == "verified" and aal != "aal2":
                return 422, {"error_code": "insufficient_aal"}
            self.factors.remove(factor)
            self.sessions = dict.fromkeys(self.sessions, "aal1")
            return 200, {"id": factor_id}
        if rest == ["challenge"]:
            self.challenges.add(made := str(uuid4()))
            return 200, {"id": made}
        if body["challenge_id"] not in self.challenges or body["code"] != CODE:
            return 422, {"error_code": "mfa_verification_failed"}
        self.challenges.remove(body["challenge_id"])
        factor["status"] = "verified"
        answer = self.issue(session, "aal2")
        self._end({s for s, a in self.sessions.items() if a != "aal2"})
        return 200, answer
