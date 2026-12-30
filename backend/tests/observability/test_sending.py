"""Sending traces and metrics away, once an address is given: started once, cleaned, and flushed at the end."""

from types import SimpleNamespace
from uuid import uuid4

import anyio
import pytest
from opentelemetry.sdk.trace.export import SpanExportResult

from finode.observability import current, refusals, telemetry


class Exporter:
    def __init__(self) -> None:
        self.did: list[str] = []

    def export(self, spans: object) -> SpanExportResult:
        self.did.append("export")
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        self.did.append("shutdown")

    def force_flush(self, timeout_millis: int = 0) -> bool:
        self.did.append("flush")
        return True


def test_the_cleaning_exporter_passes_everything_on():
    to = Exporter()
    cleaned = telemetry.CleanedExporter(to)
    assert cleaned.export([]) is SpanExportResult.SUCCESS and cleaned.force_flush()
    cleaned.shutdown()
    assert to.did == ["export", "flush", "shutdown"]


def test_sending_starts_once_and_is_flushed(monkeypatch: pytest.MonkeyPatch):
    made: list[str] = []
    flushed: list[str] = []
    monkeypatch.setattr(telemetry, "_sending", None)
    monkeypatch.setattr(telemetry, "OTLPSpanExporter", lambda endpoint: made.append(endpoint) or Exporter())
    monkeypatch.setattr(telemetry, "OTLPMetricExporter", lambda endpoint: made.append(endpoint))
    monkeypatch.setattr(telemetry, "BatchSpanProcessor", lambda exporter: exporter)
    reader = SimpleNamespace(force_flush=lambda: flushed.append("metrics"))
    monkeypatch.setattr(telemetry, "PeriodicExportingMetricReader", lambda exporter: reader)
    monkeypatch.setattr(
        telemetry,
        "tracer_provider",
        SimpleNamespace(add_span_processor=lambda p: None, force_flush=lambda: flushed.append("traces")),
    )
    monkeypatch.setattr(telemetry, "meter_provider", SimpleNamespace(add_metric_reader=lambda r: None))
    telemetry.start(None)
    telemetry.flush()
    assert (made, flushed) == ([], [])
    telemetry.start("https://watch.test/")
    telemetry.start("https://watch.test/")
    assert made == ["https://watch.test/v1/traces", "https://watch.test/v1/metrics"]
    telemetry.flush()
    assert flushed == ["traces", "metrics"]


def test_a_note_outside_a_request_goes_nowhere():
    assert current.current.get() is None
    current.note_user(uuid4())
    current.forget_user()
    assert current.current.get() is None


def test_an_error_that_is_no_refusal_is_not_answered_as_one():
    with pytest.raises(ZeroDivisionError):
        anyio.run(refusals.refused, SimpleNamespace(), ZeroDivisionError())
