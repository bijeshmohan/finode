"""OpenTelemetry: traces and metrics, made by the libraries' own instrumentation and sent wherever
`OTEL_EXPORTER_OTLP_ENDPOINT` says (nowhere until it is set). FastAPI makes a span and the timings for each request, and
SQLAlchemy and httpx one for each query and each call to Supabase.

Only the attributes named here leave the process. An address, what was searched for and an error's message can hold
what a person typed, and a library may start recording something new in any version, so the list is of what may go,
never of what may not."""

import os
from collections.abc import Sequence
from uuid import uuid4

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.metrics.view import ExplicitBucketHistogramAggregation, View
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.trace import Status
from starlette.types import Scope

from ..version import VERSION

# The stable names for requests and queries, not the older ones the instrumentation still falls back to.
os.environ.setdefault("OTEL_SEMCONV_STABILITY_OPT_IN", "http,database")

MAY_LEAVE = frozenset(
    {
        "http.request.method",
        "http.response.status_code",
        "http.route",
        "url.scheme",
        "server.address",
        "server.port",
        "network.protocol.name",
        "network.protocol.version",
        "error.type",
        "db.system.name",
        "db.operation.name",
        "db.response.status_code",
        "db.query.text",  # the statement with placeholders: the values are passed apart from it
        "mcp.method.name",
        "gen_ai.tool.name",
    }
)

# Asked for every few seconds by whatever watches the server.
HEALTH = frozenset({"/api/health", "/api/health/ready"})

# Fewer steps than FastAPI's own 14: each is a series kept per route, status and process.
_SECONDS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)


def unwatched(scope: Scope) -> bool:
    return scope.get("path") in HEALTH


def cleaned(span: ReadableSpan) -> ReadableSpan:
    """The span with only what may leave: no error message, no event, no link."""
    attributes = {k: v for k, v in (span.attributes or {}).items() if k in MAY_LEAVE}
    return ReadableSpan(
        name=span.name,
        context=span.get_span_context(),
        parent=span.parent,
        resource=span.resource,
        attributes=attributes,
        kind=span.kind,
        instrumentation_scope=span.instrumentation_scope,
        status=Status(span.status.status_code),
        start_time=span.start_time,
        end_time=span.end_time,
    )


class CleanedExporter(SpanExporter):
    def __init__(self, to: SpanExporter) -> None:
        self.to = to

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self.to.export([cleaned(s) for s in spans])

    def shutdown(self) -> None:
        self.to.shutdown()

    def force_flush(self, timeout_millis: int = 30_000) -> bool:
        return self.to.force_flush(timeout_millis)


# Each server process is an instance of its own, or their counts would overwrite each other's.
_resource = Resource.create({"service.name": "finode", "service.version": VERSION, "service.instance.id": str(uuid4())})
# They exist even when nothing is sent: a request's trace id is what ties its log lines together.
tracer_provider = TracerProvider(resource=_resource)
meter_provider = MeterProvider(
    resource=_resource,
    views=[View(instrument_name="http.*.request.duration", aggregation=ExplicitBucketHistogramAggregation(_SECONDS))],
)
# For the libraries that only look there (the MCP server).
trace.set_tracer_provider(tracer_provider)
metrics.set_meter_provider(meter_provider)

_sending: PeriodicExportingMetricReader | None = None


def start(endpoint: str | None) -> None:
    """Begin sending, once per process. What the service asks for to let us in is read by the exporters themselves
    (`OTEL_EXPORTER_OTLP_HEADERS`)."""
    global _sending
    if not endpoint or _sending is not None:
        return
    base = endpoint.rstrip("/")
    tracer_provider.add_span_processor(
        BatchSpanProcessor(CleanedExporter(OTLPSpanExporter(endpoint=f"{base}/v1/traces")))
    )
    _sending = PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=f"{base}/v1/metrics"))
    meter_provider.add_metric_reader(_sending)


def flush() -> None:
    """Send what is waiting, before the process ends."""
    if _sending is not None:
        tracer_provider.force_flush()
        _sending.force_flush()  # the provider's own flush leaves out a reader added later
