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
- **Who asked stays on the server.** `user.id` is on the request's log line and never on a trace. `client.address` is there only when a request was refused (401, 403, 429), to see somebody guessing. The collector drops both before anything goes on: the privacy policy promises it, and the app stores want a person's permission before anything about them goes to another company ([stores.md](stores.md)).

A new log line uses `logging.getLogger(__name__)` with finode's own fixed words, plus facts through `extra`. An exception's text goes in only when finode wrote it and it holds no value, as in `auth/flows.py`.

## A request's line

```json
{"timestamp": "2026-12-26T05:13:58.286+00:00", "severity": "INFO", "logger": "finode.request", "message": "request",
 "trace_id": "c55d4f89c6b680411b982acaf8be1b98", "span_id": "f14831ab07949537", "http.request.method": "GET",
 "http.route": "/api/accounts/{account_id}", "http.response.status_code": 200, "duration_ms": 41, "user.id": "…"}
```

Every line logged while a request is answered has its `trace_id`, and the answer carries it too (`X-Trace-ID`), so one failing screen can be followed from the browser to the query. Names are OpenTelemetry's where it has one. Some requests say more: `change` and `outcome` for a phone's change (`refused`, `clash`…), `gen_ai.tool.name` for an assistant's call. A route is written as its pattern; an address no route answers has none.

**Which app asked** is `client.app` (`web`, `ios`, `android`) and `client.version`, from the `X-Finode-Client` header each app sends (`ios/1.0.0 (12)`; the web's version is the name of its built file). Anything of another shape is not written down.

**Why something was refused** (`refusals.py`) is told by the rule's place in the code, never by the message the person got, which can repeat what they typed. It is read from the error itself, so a new rule needs nothing:

| On the line | Says |
|---|---|
| `code.file.path`, `code.function.name`, `code.line.number` | the rule that said no, such as `finode/services/ledger/account.py`, `AccountService._check_name_free`, `518`. The line is that of the version that was running |
| `error.type` | the kind of error. For what does not have the right shape (422), the kind of misfit (`missing`, `uuid_parsing`) |
| `refused.field` | on a 422, the field at the top of what was sent (`body.rows`). No deeper: there a name can be one that was typed |

The same is said of a phone's change that was refused (the answer is a 200, with `outcome` `refused`) and of an assistant's call.

```bash
docker compose logs app --no-log-prefix | grep '"severity": "ERROR"'
docker compose logs app --no-log-prefix | grep <trace id>
docker compose logs app --no-log-prefix | grep '"code.function.name"'   # everything that was refused, and by which rule
```

The first lines of a start are the FastAPI command's own banner, not JSON. The `web` container logs only what failed, without the query string (a reset link's secret is there) or the visitor's address. The nightly backup says `backup ok` or, as an `ERROR`, `backup failed`. Traefik is set up outside this repository: if its access log is on, it has whole addresses in it.

## Crash reports

A crash on a phone or in the browser never reaches the server by itself. **An app tells of it only if the person allows it** (the owner's choice, 2026-12-26): **Send crash reports** in Settings, off by default and kept on that device alone. After the first crash finode asks once, and the answer sets the switch; whoever says no is not asked again. No library does this, since what a library collects counts as finode's own in both stores ([stores.md](stores.md)).

| App | How it knows | When it asks and sends |
|---|---|---|
| iPhone | iOS says so (MetricKit, `Finode/Crashes/CrashReports.swift`) | when iOS hands the report over, usually as finode next opens |
| Android | finode's own handler writes it down as it goes down (`crash/CrashReports.kt`). A crash in the system's own code, or a finode that hangs, is not seen | as finode next opens |
| Web | a page that failed to draw (`app/CrashPage.tsx`), or an error nothing caught (`hooks/crashes.tsx`) | at once. Only a page that failed to draw asks |

Each sends `POST /api/crashes`: the app and its version, the system's version (the browser's on the web), the phone's model, the error's type and the places in the code. **Never the error's message**, which can repeat what was typed: the apps leave it out, and the server refuses anything that does not look like code (`schemas/crash.py`). A report needs no sign-in, since the phone apps work without an account; twenty a day from one address, and a thousand from all of them, are taken, so that nobody fills the log. Neither its line nor its request's says whose it was (`current.forget_user`). It is one `ERROR` line, "an app stopped working", so the error alert tells of it. No table holds it: it is gone when the log is.

```bash
docker compose logs app --no-log-prefix | grep '"client.app"'
```

To turn the places into lines of code, use the same version of the app:

- **iPhone:** `Finode@<build id>+<offset>`, for `atos` on the Mac that built it ([ios/README.md](../../../ios/README.md), "Reading a crash report").
- **Android:** a release is shrunk, so `retrace` with that build's `mapping.txt` ([android/README.md](../../../android/README.md), "Reading a crash report").
- **Web:** `name@/assets/index-….js:row:column`. Check out the commit that was deployed, run `npx vite build --sourcemap` in `frontend/`, and look the row and column up in the `.map` file.

## Health

- `GET /api/health`: the server answers. Docker asks this one. It leaves the database out on purpose, since Traefik stops sending anything to an unhealthy container.
- `GET /api/health/ready`: it also reaches its database, else 503. Watch this one from outside.

Neither needs a sign-in, and neither is logged or traced while it is well.

## Turning it on

Off, finode only writes its log. On, `compose.observe.yaml` adds a **collector** (OpenTelemetry's own, set up by `observability/collector.yaml`) that passes everything on to a service that takes OTLP. Written for Grafana Cloud's free plan; another service needs only another address, and its own dashboard.

```mermaid
flowchart LR
  app[app] -- traces, metrics --> c[collector]
  app & web & backup -- log lines, by Docker --> c
  c -- asks every minute --> ready["/api/health/ready"]
  c -- "without who asked" --> g[Grafana Cloud]
```

1. Sign up at grafana.com. A trial of the paid plan may start by itself; the free plan is what is left when it ends. Then, in your own Grafana (`https://<name>.grafana.net`):
   1. Open the **OpenTelemetry** setup page and, in the box "Already know what you're doing?", click **View connection details**. (Not Kubernetes, Linux or Serverless: those install a collector of their own.)
   2. Under **Token name** type `finode`, click **Create token** and keep the token somewhere safe. It is shown once.
   3. Use **Copy to clipboard** on the box below it. It has the endpoint, which ends in `/otlp`, and in its last line (`OTEL_EXPORTER_OTLP_HEADERS`) `Authorization=Basic …`. A `%20` after `Basic` stands for a space. There is no need to click Next.
2. In the server's `.env`:
   ```
   COMPOSE_FILE=compose.yaml:compose.observe.yaml
   OBSERVE_OTLP_ENDPOINT=<the endpoint, ending in /otlp>
   OBSERVE_OTLP_AUTHORIZATION="Basic <the token>"
   ```
   Check the file with `docker compose config --quiet && echo OK`, then run `docker compose up -d --build`. `docker compose logs collector --tail 30` should show no error that repeats, and the numbers reach Grafana within a few minutes.
3. In Grafana, open `https://<name>.grafana.net/org/serviceaccounts/create` (**Administration › Users and access › Service accounts**). Give it a display name and the role **Admin**, click **Create**, then **Add service account token** and **Generate token**. Then, from any computer with this repository:
   ```bash
   GRAFANA_URL=https://<name>.grafana.net GRAFANA_TOKEN=<token> GRAFANA_ALERT_EMAIL=<you> scripts/grafana.sh
   ```
   It adds the dashboard and the alerts, prints where the dashboard is (`/d/finode`), and brings them up to date when run again. Delete the service account afterwards. The dashboard's Backups stays at 0 until the first night.

To turn it off, take the three lines out of `.env` and run `docker compose up -d --remove-orphans`.

| Alert | When |
|---|---|
| finode is down | `/api/health/ready` has not answered for about four minutes, or the whole machine has gone quiet |
| finode logged an error | any `ERROR` line in the last ten minutes: a request, a sign-in, a failed backup |
| finode is slow | for ten minutes, one request in twenty takes over two seconds (and there were more than twenty) |
| the server's disk is nearly full | over 85% for ten minutes |
| no backup last night | no `backup ok` for 26 hours. It fires once on the first day, until the first night's backup |

- **The collector has its own list of what may leave**, for log lines (`keep_keys`): a new fact on a log line reaches Grafana only once it is named there. A line that is not JSON never leaves, and neither does another library's message.
- **It gets the lines from Docker's fluentd log driver, not from Docker's folder**, where every container's settings and secrets are. `docker compose logs` works as before, and a collector that is down does not hold finode up; the lines it misses are still in `docker compose logs`.
- "Down" is seen from inside the server. A broken address, certificate or Traefik is not noticed.
- Change the dashboard and the alerts in `observability/*.json`, not only in Grafana, or the next run of the script puts them back.

## Settings

`FINODE_LOG_FORMAT` (`text`; the image sets `json`), `FINODE_LOG_LEVEL` (`info`), `OTEL_EXPORTER_OTLP_ENDPOINT` (the base address) and `OTEL_EXPORTER_OTLP_HEADERS` (what lets finode in there; a secret, so only in `.env`). Each server process is an instance of its own (`service.instance.id`), or their counts would overwrite each other.
