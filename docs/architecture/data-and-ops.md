# Data and operations

## The database

Production uses **Supabase Postgres**; tests use an in-memory SQLite database per test (`backend/tests/conftest.py` builds the schema directly and overrides `get_db_session`). Every table that belongs to a contact has a `user` column holding the Supabase user id.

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
    PROFILES ||--o{ API_TOKENS : has
    PROFILES ||--o{ OAUTH_GRANTS : has
```

| Table | Holds |
|---|---|
| `profiles` | one row per person: names and currency. Per-person settings are typed columns here, not a key-value store. |
| `books` | the book a person's ledger is kept in, one each for now; accounts, transactions and postings carry its `book_id` |
| `accounts` | the account tree (parent, `closed_on`, `type` on the accounts a person adds, `system_key` on each type's own parent, `contact_id` on a contact's, a card's bill days, note) |
| `transactions`, `postings` | the ledger (see [The ledger](ledger.md)) |
| `envelopes`, `moves`, `legs` | the budget's own ledger, in the same book: envelopes, money moving between them, and what each movement did to each envelope (see [The budget](budget.md)) |
| `tags`, `transaction_tags` | a person's tags and the entries that carry them |
| `contacts` | the contacts in the ledger; the accounts that say what is owed carry their id, `accounts.contact_id` (see [Contacts](../developer/reference/contacts.md)) |
| `api_tokens`, `oauth_grants` | assistant access (see [MCP and authentication](mcp-and-auth.md)) |

The `users` model in `models/auth.py` only mirrors Supabase's `auth.users` so foreign keys can point at it; Supabase owns that table.

## Migrations

Schema is managed by **Alembic**; the app does not create tables at start-up. The model and the migrations together are the source of truth.

```bash
uv run alembic upgrade head                                   # apply
uv run alembic revision --autogenerate -m "describe the change"   # create (always review the file)
```

A few migrations refuse to run, changing nothing, when the data would not fit (for example the two-levels and single-currency migrations); one cannot be undone (single currency), so you restore a backup instead. In production the `migrate` compose service runs `alembic upgrade head` and the app starts only after it completes. **Take a backup before a migration.**

## Configuration

`backend/finode/config.py` exposes `settings` (pydantic-settings), reading `FINODE_*` environment variables and an optional `.env`. Keys without the `FINODE_` prefix are ignored, so one `.env` serves both the app and docker compose. New configuration goes in `config.py`, not into constants.

Main groups: database (`database_url`, `database_echo`, `database_connections`), Supabase (`supabase_url`, `supabase_audience`, `supabase_anon_key`, `supabase_service_role_key`), sign-up (`signup_code`, `max_users`), cookies (`cookie_secure`), assistants (`mcp_rate_limit`), the clock (`timezone`), per-person limits (`max_*`), and `api_docs`. The README lists the common ones with defaults.

## Import, export, backup, restore

| | Format | Rules |
|---|---|---|
| **Export** | plain-text ledger journal (`/export`, `/api/export`) or CSV | always allowed |
| **Import** | the same journal format (`backend/finode/ledger/` parses it, `services/data/data.py` maps it to accounts and transactions) | only while you have no transactions; preview first; all-or-nothing; unsupported input (conversions, prices, include, …) is an error with its line number |
| **Backup** | one JSON file, `finode-backup` version 6 (`services/data/backup.py`) | everything you recorded: settings, accounts, contacts, transactions, budget plan. Access tokens, connected apps and the audit history are deliberately left out |
| **Restore** | that file | only into an empty ledger; validated first; all-or-nothing; everything gets new ids |

When you add a model or an account/budget flag, add it to the backup and to `backend/tests/data/test_backup.py`, or it will silently be missing from backups.

## Deployment

```mermaid
flowchart LR
    subgraph Host
        T["Traefik<br/>(existing, external network)"]
        subgraph "docker compose project finode"
            M["migrate<br/>one-off"]
            A["app<br/>fastapi run, WEB_CONCURRENCY workers"]
            B["backup<br/>postgres image, nightly pg_dump"]
        end
        FS[("./backups")]
    end
    T --> A
    M -->|"alembic upgrade head"| DB[("Supabase Postgres")]
    A --> DB
    B --> DB
    B --> FS
```

- `docker compose up -d --build` builds the image, runs `migrate`, then starts `app` behind Traefik and `backup`.
- The **Dockerfile** is multi-stage: `uv` resolves `uv.lock` into `/opt/venv`; the runtime stage copies only that venv plus `backend/finode/`, `backend/migrations/`, `alembic.ini` and `pyproject.toml` (needed for the entrypoint). If a new top-level file is needed at runtime, add it to the `COPY` lines.
- The app publishes **no ports**; only Traefik reaches it, so `FORWARDED_ALLOW_IPS` trusts its `X-Forwarded-*` headers. Rate limiting depends on the real client address coming from those headers, so keep it.
- **Nightly backup:** `scripts/db-backup.sh` dumps the `public` schema, gzips it, verifies it (gzip test and the ledger tables present) before it replaces a `.partial` file, and removes files older than `BACKUP_KEEP_DAYS` (14). Take one on demand with `docker compose run --rm -e BACKUP_ONCE=1 backup`. Logins live in Supabase Auth, not in the dump. Once `RESTIC_REPOSITORY` is set, an encrypted copy goes to storage elsewhere right after it.
- **Deploy checklist:** container healthy; `/api/health/ready` answers 200; no tracebacks in `docker compose logs app --since 3m`; `/login` answers 200 (the proxy can briefly answer 404 right after a restart).

## Limits and rate limiting

Per person, `settings.max_*` (0 = no limit) bound accounts, transactions in total, new transactions a day, postings per transaction and the restore upload size. `limits.ensure_room` raises `LimitReached`; any new way of creating accounts or transactions must go through a service or call it. Sign-in and sign-up attempts are slowed per address, and the MCP endpoint per token.

## Erasing and leaving

Profile › Your data offers **Erase my books** and **Delete my account**. `services/data/erase.py` walks *every table that has a `user_id` column*, children first, so a new table is erased without anyone remembering it. Erasing the books keeps `profiles`, `api_tokens` and `oauth_grants`.
