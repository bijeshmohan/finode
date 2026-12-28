# Architecture overview

finode is one FastAPI application with two front doors over the same business code, and three apps on top:

- the **JSON API** under `/api`, which **the finode app** (React, in `frontend/`) uses for everything, and the native iPhone and Android apps (`ios/`, `android/`) and scripts too;
- the **MCP server** at `/mcp`, for AI assistants.

Both call the same services, so a rule such as "a transaction must balance" exists once. The app is static files on the same address: Traefik sends the API's paths to the FastAPI container and everything else to the app's. The native apps keep their own books on the phone and work without the server; signing in syncs the two ([sync](../developer/reference/sync.md)).

## The layers

```mermaid
flowchart TD
    subgraph FD["Front doors"]
        A["JSON API<br/>routers/*  (/api)"]
        M["MCP server<br/>mcp_server/tools.py  (/mcp)"]
    end
    S["Services<br/>backend/finode/services: rules and orchestration"]
    R["Repositories<br/>backend/finode/repositories: queries, always scoped to one user"]
    D[("Database<br/>SQLite in tests, Postgres on Supabase")]
    W["finode app<br/>frontend/ (React)"] --> A
    P["iPhone and Android apps<br/>ios/, android/ (their own books)"] -- "sync" --> A
    A --> S
    M --> S
    S --> R
    R --> D
```

| Layer | Folder | Job | Must not |
|---|---|---|---|
| Front doors | `routers/`, `mcp_server/` | Turn a request into a service call and the answer into JSON or a tool result. Turn "not found" into a 404. | Touch the database, or repeat a ledger rule. |
| Services | `services/` | The rules: balancing a transaction, deriving balances, the budget arithmetic, backup. | Know about HTTP. |
| Repositories | `repositories/` | Persistence. Every query is filtered by the signed-in user (`self.uid`). | Hold business rules. |
| Models | `models/` | SQLModel tables, the source of truth for the schema together with the Alembic migrations. `sync_triggers.py` has the triggers that record each change for the phones. | |
| Schemas | `schemas/` | Pydantic request and response shapes (`*Base`, `*Create`, `*Read`, `*Update`). | |

These sit beside the main stack:

- `ledger/` reads and writes the plain-text ledger journal format (used by import and export). It has no dependency on the rest.
- `frontend/` is the app: it reads one view per screen (`/api/views/…`, built by `services/pages/`) and saves through the API. See [The app](web-ui.md).
- `observability/` (in `backend/finode/`) writes the log and OpenTelemetry's traces and metrics; the folder of the same name at the root holds the collector's settings, the dashboard and the alerts. See [observability](../developer/reference/observability.md).

## How a request travels

```mermaid
sequenceDiagram
    participant B as Browser
    participant T as Traefik (TLS)
    participant F as FastAPI
    participant D as dependencies.py
    participant S as Service
    participant R as Repository
    participant DB as Database
    B->>T: POST /api/entries (cookie, X-Finode: 1)
    T->>F: forwarded request (X-Forwarded-* headers)
    F->>D: require_authenticated_user reads the cookie
    D->>D: verify the token (refresh it if expired); a change must come from the app's own address
    D->>S: build services for this user (session + user id)
    F->>S: EntryService.create(...)
    S->>S: validate: balanced, accounts are the user's, limits
    S->>R: write transaction and postings
    R->>DB: INSERT (all in one database transaction)
    S-->>F: result
    F-->>B: 201 with what was recorded; the app refreshes its views
```

`backend/finode/dependencies.py` is the place where a request becomes "this user": it opens a database session, resolves the user from the cookie or bearer token, and constructs repositories and services bound to that user id. Handlers receive ready-made services (`Accounts`, `Envelopes`, `Entries`, …) as typed parameters.

## Start-up and background work

`backend/finode/main.py` wires everything:

- mounts the JSON routers under `/api` and `/mcp` as a plain ASGI route (every other path is the app's, served by its own container);
- registers small middlewares: sending a refreshed login cookie, refusing to be framed, compressing answers, and one log line per request;
- in the `lifespan`, starts sending traces and metrics (when an address is set) and runs the MCP session managers.

The application does **not** create tables at start-up. Schema changes are Alembic migrations, applied by the `migrate` container before the app starts.

## The pieces around the app

```mermaid
flowchart LR
    U["Browser / phone"] --> TR["Traefik<br/>(TLS, routing)"]
    AI["Claude, other AI assistants"] --> TR
    TR -- "/api, /mcp, /.well-known" --> APP["app<br/>(FastAPI, 2 workers)"]
    TR -- "everything else" --> WEB["web<br/>(nginx: the finode app)"]
    APP --> PG[("Supabase Postgres<br/>ledger data")]
    APP <--> SB["Supabase Auth<br/>sign-in, OAuth server"]
    MIG["migrate<br/>(alembic upgrade head)"] --> PG
    BK["backup<br/>(nightly pg_dump)"] --> PG
    BK --> FILES["./backups on the host"]
    BK -. "encrypted copy, once set up" .-> OFF["storage elsewhere"]
    APP -. "logs, traces, metrics, once set up" .-> COL["collector"] -.-> OBS["Grafana Cloud"]
```

See [Data and operations](data-and-ops.md) for deployment details and [MCP and authentication](mcp-and-auth.md) for the sign-in flows.

## Cross-cutting rules worth knowing

- **Isolation.** Every table of finode's own carries a `user_id` column and every query filters on it. `backend/tests/guards/test_isolation.py` is the guard: it classifies every route and tries to reach person A's data as person B.
- **One currency per person.** Stored amounts are plain numbers; the currency (`profiles.currency`) only decides how they are labelled and how many decimals are allowed.
- **Derived, not stored.** Balances, envelope balances and Unallocated are computed on demand from the postings and the budget's legs, so editing the ledger cannot leave them stale.
- **Today.** Code asks `clock.local_today()`, never `date.today()`, so "today" follows `FINODE_TIMEZONE`.
- **Queries per screen.** Each query is a ~15 ms round trip to the hosted database, so a view must not query once per row, and what several services ask for repeatedly (accounts, postings, the profile) is loaded once per request by the session's read memory (`repositories/cache.py`; it forgets on every write). `backend/tests/guards/test_query_counts.py` fails when the statement count grows with the data or a view exceeds its ceiling.
- **Compression.** The API's JSON is gzip-compressed (`GZipMiddleware`); the app's files are compressed by nginx.

Next: [The ledger](ledger.md).
