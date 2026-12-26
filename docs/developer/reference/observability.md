# Observability

How to see whether finode is up, what is slow and what failed, without the log or anyone it is sent to learning what people record. Built on [OpenTelemetry](https://opentelemetry.io/), the open standard, so any service that takes OTLP can show it (the owner's choice, 2026-12-26). The code is `backend/finode/observability/`.

| Signal | Made by | Goes to |
|---|---|---|
| **Logs** | `logs.py` and `requests.py`: a JSON object per line | the container's output (`docker compose logs app`), 50 MB kept per container (`compose.yaml`) |
| **Traces** | FastAPI's own support (a span per request), SQLAlchemy's (per query), httpx's (per call to Supabase) and the MCP library's | `OTEL_EXPORTER_OTLP_ENDPOINT`; nowhere until it is set |
| **Metrics** | the same libraries: `http.server.request.duration` by route and status, `http.server.active_requests`, database connections in use | the same |

## What is never in it

**Nothing a person typed goes into a log, a trace or a metric**: no payee, note, amount, name, email, search text or address with an id in it.

- **An error is told by its type, its code path and, from the database, its code and constraint.** Its message is left out, because it can repeat what was typed (`logs.stack_of`). In the text log, for developing, it is there.
- The database engine has `hide_parameters`, or SQLAlchemy would list the values being saved in the error itself.
- **A span leaves the process with only the attributes named in `telemetry.MAY_LEAVE`**: a list of what may go, since a library can start recording something new in any version. FastAPI records the whole query string, for one.
- **Who asked stays on the server.** `user.id` is on the request's log line and never on a trace. `client.address` is there only when a request was refused (401, 403, 429), to see somebody guessing. Whatever ships these logs anywhere else must drop both first: the privacy policy promises it, and the app stores want a person's permission before anything about them goes to another company ([stores.md](stores.md)).

A new log line uses `logging.getLogger(__name__)` with finode's own fixed words, plus facts through `extra`. An exception's text goes in only when finode wrote it and it holds no value, as in `auth/flows.py`.

## A request's line

```json
{"timestamp": "2026-12-26T05:13:58.286+00:00", "severity": "INFO", "logger": "finode.request", "message": "request",
 "trace_id": "c55d4f89c6b680411b982acaf8be1b98", "span_id": "f14831ab07949537", "http.request.method": "GET",
 "http.route": "/api/accounts/{account_id}", "http.response.status_code": 200, "duration_ms": 41, "user.id": "…"}
```

Every line logged while a request is answered has its `trace_id`, and the answer carries it too (`X-Trace-ID`), so one failing screen can be followed from the browser to the query. Names are OpenTelemetry's where it has one. Some requests say more: `change` and `outcome` for a phone's change (`refused`, `clash`…), `gen_ai.tool.name` for an assistant's call. A route is written as its pattern; an address no route answers has none.

```bash
docker compose logs app --no-log-prefix | grep '"severity": "ERROR"'
docker compose logs app --no-log-prefix | grep <trace id>
```

The first lines of a start are the FastAPI command's own banner, not JSON. The `web` container logs only what failed, without the query string (a reset link's secret is there) or the visitor's address. The nightly backup says `backup ok` or, as an `ERROR`, `backup failed`. Traefik is set up outside this repository: if its access log is on, it has whole addresses in it.

## Health

- `GET /api/health`: the server answers. Docker asks this one. It leaves the database out on purpose, since Traefik stops sending anything to an unhealthy container.
- `GET /api/health/ready`: it also reaches its database, else 503. Watch this one from outside.

Neither needs a sign-in, and neither is logged or traced while it is well.

## Settings

`FINODE_LOG_FORMAT` (`text`; the image sets `json`), `FINODE_LOG_LEVEL` (`info`), `OTEL_EXPORTER_OTLP_ENDPOINT` (the base address) and `OTEL_EXPORTER_OTLP_HEADERS` (what lets finode in there; a secret, so only in `.env`). Each server process is an instance of its own (`service.instance.id`), or their counts would overwrite each other.
