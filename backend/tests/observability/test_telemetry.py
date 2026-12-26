"""What OpenTelemetry is told: enough to see what is slow or failing, and nothing a person typed or who they are."""

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from finode import dependencies
from finode.auth import session as supabase
from finode.auth.identity import require_authenticated_user
from finode.config import settings
from finode.main import app
from finode.observability import telemetry
from tests.conftest import TEST_USER_ID

REAL_ENGINE = dependencies.engine  # conftest swaps it for a scratch one while a test runs
SECRET = "Rao-4512"

sent = InMemorySpanExporter()


@pytest.fixture(autouse=True, scope="module")
def sending():
    telemetry.tracer_provider.add_span_processor(SimpleSpanProcessor(telemetry.CleanedExporter(sent)))


@pytest.fixture(autouse=True)
def nothing_sent_yet():
    sent.clear()


def said(spans: tuple[ReadableSpan, ...]) -> str:
    return " ".join(s.to_json() for s in spans)


def server_spans() -> list[ReadableSpan]:
    """The server's own, without the test client's (it calls through httpx, which is watched too)."""
    return [s for s in sent.get_finished_spans() if s.kind is SpanKind.SERVER]


def server_span() -> ReadableSpan:
    (span,) = server_spans()
    return span


def test_a_request_is_a_span_named_by_its_route(client: TestClient):
    answer = client.get(f"/api/transactions/?q={SECRET}")
    span = server_span()
    assert span.name == "GET /api/transactions/"
    assert span.attributes is not None
    assert span.attributes["http.route"] == "/api/transactions/"
    assert span.attributes["http.response.status_code"] == 200
    assert answer.headers["X-Trace-ID"] == f"{span.context.trace_id:032x}"
    everything = said(sent.get_finished_spans())
    assert SECRET not in everything and str(TEST_USER_ID) not in everything


def test_an_error_leaves_as_its_type_only(client: TestClient):
    def broken():
        raise RuntimeError(SECRET)

    app.dependency_overrides[require_authenticated_user] = broken
    TestClient(app, raise_server_exceptions=False).get(f"/api/accounts/{SECRET}")
    span = server_span()
    assert span.attributes is not None
    assert span.attributes["error.type"] == "RuntimeError" and span.attributes["http.response.status_code"] == 500
    assert SECRET not in said(sent.get_finished_spans())


def test_a_health_check_is_no_span(client: TestClient):
    client.get("/api/health")
    assert not server_spans()


@pytest.mark.skipif(REAL_ENGINE.dialect.name != "sqlite", reason="never touches a real database")
def test_a_failed_query_leaves_without_its_values():
    with pytest.raises(DBAPIError) as failed, REAL_ENGINE.connect() as c:
        c.execute(text("select x from no_such_table where payee = :payee"), {"payee": SECRET})
    assert SECRET not in str(failed.value), "the error itself does not list the values either"
    spans = sent.get_finished_spans()
    assert "no_such_table" in said(spans) and SECRET not in said(spans)


def test_a_call_to_supabase_is_a_span_without_its_address(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", f"http://127.0.0.1:9/{SECRET}")
    monkeypatch.setattr(settings, "supabase_anon_key", "key")
    with pytest.raises(supabase.AuthUnavailableError):
        supabase.sign_in("asha@example.com", SECRET)
    (span,) = sent.get_finished_spans()
    assert span.name == "POST" and span.attributes is not None
    assert span.attributes["server.address"] == "127.0.0.1"
    assert SECRET not in said((span,)) and "asha" not in said((span,))


def test_nothing_is_sent_until_an_address_is_set(monkeypatch):
    monkeypatch.setattr(telemetry, "OTLPSpanExporter", lambda **_: pytest.fail("it must not start"))
    telemetry.start(None)
    telemetry.start("")
    telemetry.flush()


def test_the_timings_are_kept_by_route_and_never_by_address(client: TestClient):
    reader = InMemoryMetricReader()
    telemetry.meter_provider.add_metric_reader(reader)
    try:
        client.get(f"/api/transactions/?q={SECRET}")
        client.get(f"/api/{SECRET}")
        data = reader.get_metrics_data()
    finally:
        telemetry.meter_provider.remove_metric_reader(reader)
    assert data is not None
    told = data.to_json()
    assert "http.server.request.duration" in told and "/api/transactions/" in told
    assert SECRET not in told and str(TEST_USER_ID) not in told
