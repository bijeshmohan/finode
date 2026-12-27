"""An app says that it stopped working: what the log gets of it, and what it never gets."""

import json
import logging
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from finode.main import app
from finode.observability.logs import JsonFormatter
from finode.routers import crashes
from tests.conftest import TEST_USER_ID

REPORT = {
    "app": "android",
    "version": "1.0.0 (12)",
    "system": "Android 16",
    "device": "Pixel 9 Pro",
    "error": "java.lang.IllegalStateException",
    "places": ["app.finode.ui.tags.Tags.row(Tags.kt:41)", "Row@/assets/index-a_b.js:1:234", "Finode+0x1a2b4"],
}


class Kept(logging.Handler):
    """The JSON lines, written as they are logged: a request's ids are gone once it is over."""

    def __init__(self) -> None:
        super().__init__()
        self.setFormatter(JsonFormatter())
        self.lines: list[dict] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(json.loads(self.format(record)))


@pytest.fixture
def kept() -> Iterator[Kept]:
    crashes._sent.clear()
    handler = Kept()
    root = logging.getLogger()
    root.addHandler(handler)
    yield handler
    root.removeHandler(handler)
    crashes._sent.clear()


def test_a_crash_is_an_error_in_the_log_without_who_sent_it(client: TestClient, kept: Kept):
    assert client.post("/api/crashes", json=REPORT).status_code == 204
    (line,) = [k for k in kept.lines if k["logger"] == "finode.routers.crashes"]
    assert (line["severity"], line["error.type"]) == ("ERROR", REPORT["error"])
    assert (line["client.app"], line["client.version"]) == ("android", "1.0.0 (12)")
    assert line["exception.stacktrace"].splitlines() == REPORT["places"]
    assert str(TEST_USER_ID) not in json.dumps(kept.lines), "the request's own line shares the trace id"


@pytest.mark.parametrize(
    "said",
    [
        {"error": "Error: no category called Rao"},
        {"places": ["paid Rao 4512"]},
        {"places": []},
        {"message": "Rao", "app": "desktop"},
        {"device": "Asha's phone"},
    ],
)
def test_what_reads_like_a_message_is_refused(client: TestClient, kept: Kept, said: dict):
    assert client.post("/api/crashes", json=REPORT | said).status_code == 422
    assert "Rao" not in json.dumps(kept.lines)


def test_an_app_that_keeps_crashing_is_heard_twenty_times_a_day(client: TestClient, kept: Kept):
    answers = [client.post("/api/crashes", json=REPORT).status_code for _ in range(21)]
    assert answers == [204] * 20 + [429]


def test_a_phone_with_no_account_can_say_so_too(kept: Kept):
    with TestClient(app) as nobody:  # nothing stands in for signing in
        assert nobody.post("/api/crashes", json=REPORT).status_code == 204
