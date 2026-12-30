"""The security headers on every answer of the API: no other site can show finode inside a frame (clickjacking), and
behind https a browser never comes back over http."""

import pytest
from fastapi.testclient import TestClient

from finode.config import settings


@pytest.mark.parametrize("path", ["/login", "/api/auth/options", "/no-such-page"])
def test_no_answer_can_be_framed(client: TestClient, path: str):
    answer = client.get(path, follow_redirects=False)
    assert answer.headers.get("x-frame-options") == "DENY"
    assert answer.headers.get("content-security-policy") == "frame-ancestors 'none'"
    assert answer.headers.get("x-content-type-options") == "nosniff"


def test_https_only_once_it_is_served_over_https(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "cookie_secure", False)
    assert "strict-transport-security" not in client.get("/api/auth/options").headers
    monkeypatch.setattr(settings, "cookie_secure", True)
    assert client.get("/api/auth/options").headers["strict-transport-security"] == "max-age=31536000"
