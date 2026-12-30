# Data and operations

## The database

Production uses **Supabase Postgres**; tests use an in-memory SQLite database per test (`backend/tests/conftest.py` builds the schema directly and overrides `get_db_session`). Every table has a `user_id` column holding its owner's Supabase user id.

```mermaid
erDiagram
    PROFILES ||--o| BOOKS : "keeps (one for now)"
    BOOKS ||--o{ ACCOUNTS : holds
    BOOKS ||--o{ TRANSACTIONS : holds
    ACCOUNTS ||--o{ ACCOUNTS : "parent_id"
    ACCOUNTS ||--o{ POSTINGS : receives
    TRANSACTIONS ||--|{ POSTINGS : has
    TRANSACTIONS ||--o{ TRANSACTION_TAGS : carries
    TAGS ||--o{ TRANSACTION_TAGS : "is on"
    BOOKS ||--o{ ENVELOPES : holds
    BOOKS ||--o{ MOVES : holds
    MOVES ||--|{ LEGS : has
    ENVELOPES ||--o{ LEGS : receives
    TRANSACTIONS ||--o| MOVES : "crosses the budget's edge as"
    CONTACTS ||--o{ ACCOUNTS : "owes and is owed on"
    CONTACTS ||--o{ OBLIGATIONS : "still to settle"
    OBLIGATIONS ||--o{ SETTLEMENTS : "cleared by"
    TRANSACTIONS ||--o| SPLITS : "a shared bill is"
    SPLITS ||--|{ SHARES : "divided into"
    PROFILES ||--o{ API_TOKENS : has
    PROFILES ||--o{ OAUTH_GRANTS : has
```

| Table | Holds |
|---|---|
| `profiles` | one row per person: names, currency and the order of the account types. Per-person settings are typed columns here, not a key-value store. |
| `books` | the book a person's ledger is kept in, one each for now; accounts, transactions and postings carry its `book_id` |
| `accounts` | the account tree, categories included (parent, `closed_on`, `type` on the accounts a person adds, `system_key` on each type's own parent, `contact_id` on a contact's, a card's bill days and rounding, a category's icon and colour, note) |
| `transactions`, `postings` | the ledger (see [The ledger](ledger.md)) |
| `envelopes`, `moves`, `legs` | the budget's own ledger, in the same book: envelopes, money moving between them, and what each movement did to each envelope (see [The budget](budget.md)) |
| `tags`, `transaction_tags` | a person's tags and the entries that carry them |
| `contacts` | the people one shares bills with, lends to or borrows from; the accounts that say what is owed carry their id, `accounts.contact_id` (see [Contacts](../developer/reference/contacts.md)) |
| `dealings`, `obligations`, `settlements` | which entries belong to a contact, each amount owed, and what cleared it |
| `splits`, `shares` | a bill shared with contacts, and each one's part |
| `requests` | the keys clients send so that a repeated request about a contact is done once |
| `sync_states`, `sync_changes`, `receipts`, `merges`, `edits` | what keeps the phones in step (see [Sync](../developer/reference/sync.md)) |
| `api_tokens`, `oauth_grants` | assistant access (see [MCP and authentication](mcp-and-auth.md)) |

The `users` model in `models/auth.py` only mirrors Supabase's `auth.users` so foreign keys can point at it; Supabase owns that table.

## Migrations

Schema is managed by **Alembic**; the app does not create tables at start-up. The model and the migrations together are the source of truth.

```bash
cd backend
uv run alembic upgrade head                                   # apply
uv run alembic revision --autogenerate -m "describe the change"   # create (always review the file)
```

A few migrations refuse to run, changing nothing, when the data would not fit (for example the single-currency migration); some cannot be undone (single currency, the end of recurring transactions), so you restore a backup instead. In production the `migrate` compose service runs `alembic upgrade head` and the app starts only after it completes. **Take a backup before a migration.**

## Configuration

`backend/finode/config.py` exposes `settings` (pydantic-settings), reading `FINODE_*` environment variables and an optional `.env`. Other keys are ignored (it reads only `WEB_CONCURRENCY` and `OTEL_EXPORTER_OTLP_ENDPOINT` besides), so one `.env` serves both the API and docker compose. New configuration goes in `config.py`, not into constants.

Main groups: database (`database_url`, `database_echo`, `database_connections`), Supabase (`supabase_url`, `supabase_audience`, `supabase_anon_key`, `supabase_service_role_key`), sign-up (`signup_code`, `open_signup`, `max_users`), passwords (`password_reset`), attempts per address (`*_attempts`, `attempt_window_minutes`), cookies (`cookie_secure`), assistants (`mcp_rate_limit`), the clock (`timezone`), per-person limits (`max_*`), the log and telemetry (`log_format`, `log_level`, `otlp_endpoint`), who runs it (`operator_name`, `support_email`, `feedback_email`, `test_notice`), and `api_docs`. The README lists the common ones with defaults.

## Import, export, backup, restore

| | Format | Rules |
|---|---|---|
| **Export** | plain-text ledger journal or CSV (`GET /api/export`) | always allowed |
| **Import** | the same journal format (`backend/finode/ledger/` parses it, `services/data/data.py` maps it to accounts, categories and transactions) | only while you have no transactions; preview first; all-or-nothing; unsupported input (conversions, prices, include, …) is an error with its line number |
| **Backup** | one JSON file, `finode-backup` version 10 (`services/data/backup.py`) | everything you recorded: settings, accounts, categories, contacts and what they owe, transactions with their envelopes, envelopes and the moves between them. Access tokens and connected apps are deliberately left out |
| **Restore** | that file, or an older version's | only into an empty ledger, or over the books you have with your password; validated first; all-or-nothing; everything gets new ids |

When you add a model or an account/budget flag, add it to the backup and to `backend/tests/data/test_backup.py`, or it will silently be missing from backups.

## Deployment

```mermaid
flowchart LR
    subgraph Host
        T["Traefik<br/>(existing, external network)"]
        subgraph "docker compose project finode"
            M["migrate<br/>one-off"]
            A["app<br/>fastapi run, WEB_CONCURRENCY workers"]
            W["web<br/>nginx: the built app"]
            B["backup<br/>nightly pg_dump"]
            C["collector<br/>only with compose.observe.yaml"]
        end
        FS[("./backups")]
    end
    T -->|"/api, /mcp, /.well-known"| A
    T -->|"everything else"| W
    A -.-> C
    M -->|"alembic upgrade head"| DB[("Supabase Postgres")]
    A --> DB
    B --> DB
    B --> FS
    B -.->|"encrypted copy, once set up"| OFF[("storage elsewhere")]
```

- `docker compose up -d --build` builds the images, runs `migrate`, then starts `app` and `web` behind Traefik, and `backup`.
- **`backend/Dockerfile`** is multi-stage: `uv` resolves `uv.lock` into `/opt/venv`; the runtime stage copies only that venv plus `backend/finode/`, `backend/migrations/`, `alembic.ini` and `pyproject.toml` (needed for the entrypoint). If a new top-level file is needed at runtime, add it to the `COPY` lines. **`frontend/Dockerfile`** builds the app from the repository root (it takes its icons from `shared/`) and serves it with nginx.
- `app` and `web` publish **no ports**; only Traefik reaches it, so `FORWARDED_ALLOW_IPS` trusts its `X-Forwarded-*` headers. Rate limiting depends on the real client address coming from those headers, so keep it.
- **Nightly backup:** `scripts/db-backup.sh` dumps the `public` schema, gzips it, verifies it (gzip test and the `transactions` table present) before it replaces a `.partial` file, and removes files older than `BACKUP_KEEP_DAYS` (14). Take one on demand with `docker compose run --rm -e BACKUP_ONCE=1 backup`. Once `RESTIC_REPOSITORY` is set, an encrypted copy goes to storage elsewhere right after it, and only that copy also holds the logins (`auth.users`, `auth.identities`), read straight from the database so they are never a file on the server.
- **Secrets:** no container gets the whole `.env`. Each service in `compose.yaml` names what it uses, held by `backend/tests/guards/test_compose_secrets.py`; a new setting in `config.py` must be named under `app`, or the server would ignore it.
- **Deploy checklist:** container healthy; `/api/health/ready` answers 200; no `ERROR` in `docker compose logs app --since 3m`; `/sign-in` answers 200 (the proxy can briefly answer 404 right after a restart).

## Limits and rate limiting

Per person, `settings.max_*` (0 = no limit) bound accounts, categories, contacts, tags, transactions in total, new transactions a day, postings per transaction and the restore upload size. `limits.ensure_room` raises `LimitReached`; any new way of creating accounts or transactions must go through a service or call it. Sign-in and sign-up attempts are slowed per address, and the MCP endpoint per token.

## Erasing and leaving

Settings › Backup, export and import offers **Erase my books** and **Delete my account**. `services/data/erase.py` walks *every table that has a `user_id` column*, children first, so a new table is erased without anyone remembering it. Erasing the books keeps `profiles`, `api_tokens` and `oauth_grants`, and starts the phones' record of changes again, so every phone reads the books afresh.
