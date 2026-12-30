"""A phone app too old for the server is refused at /api/sync alone, and told where the newer one is."""

import pytest
from fastapi.testclient import TestClient

from finode.config import settings


def asks(client: TestClient, app: str | None):
    return client.get("/api/sync", headers={"X-Finode-Client": app} if app else {})


def test_an_app_too_old_waits_with_syncing(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    assert asks(client, "ios/1.0.0 (1)").status_code == 200  # nothing is set
    monkeypatch.setattr(settings, "oldest_ios_build", 12)
    monkeypatch.setattr(settings, "ios_update_url", "https://testflight.apple.com/join/x")
    refused = asks(client, "ios/1.0.0 (11)")
    assert refused.status_code == 426
    assert refused.json()["detail"] == {
        "message": "Update finode to go on syncing.",
        "code": "app-too-old",
        "update_url": "https://testflight.apple.com/join/x",
    }
    sent = client.post("/api/sync", json={}, headers={"X-Finode-Client": "ios/1.0.0 (11)"})
    assert sent.status_code in (422, 426)
    assert client.get("/api/profile/", headers={"X-Finode-Client": "ios/1.0.0 (11)"}).status_code == 200
    for fine in ("ios/1.0.0 (12)", "ios/0.9.0 (100)", "android/1.0.0 (1)", "web/1", None):
        assert asks(client, fine).status_code == 200, fine
