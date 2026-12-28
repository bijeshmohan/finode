# finode

Personal finance on a double-entry ledger with envelope budgeting: a FastAPI +
SQLModel JSON API, an MCP server for AI assistants, and the finode app (React +
TypeScript, in `frontend/`), served on the same address as the API. Every entry
is a balanced journal entry; spending and income carry a budget category.

## Documentation

The full documentation is in [`docs/`](docs/index.md): a [user guide](docs/guide/getting-started.md),
the [architecture](docs/architecture/overview.md) with diagrams, and
[developer docs](docs/developer/code-map.md) (code map, conventions, the reasons behind the design).
This README keeps the setup, deployment and configuration notes.

## Setup

Requires Python 3.14+ and [uv](https://docs.astral.sh/uv/). The API lives in `backend/`:

```bash
cd backend
uv sync                           # install dependencies
uv run alembic upgrade head       # create / migrate the database
uv run fastapi dev                # start the API
```

(`make install`, `make migrate` and `make run` do the same from the repository root.)

The API runs at http://localhost:8000 with auto-reload. OpenAPI docs at `/docs` once you set `FINODE_API_DOCS=true` (off by default, because they are public).

The app needs Node, at the version in `frontend/.nvmrc`:

```sh
cd frontend && npm ci
npm run dev       # http://localhost:5173, passing /api on to the API above
npm run check     # what CI runs for the app
```

People sign in with email and password against Supabase Auth, so set
`FINODE_SUPABASE_URL` and `FINODE_SUPABASE_ANON_KEY` first (see Configuration).

## The app

Envelopes (where the app opens), Accounts, Categories and Tags are the four
tabs, with the "+" for a new entry docked in the middle on phones; from 60rem a sidebar replaces the tab bar. Settings
holds Your data (export, backup, import, restore, erase), Contacts
and AI assistants. Light and dark follow the system, or the choice made in
Settings. What each screen does is in
[docs/developer/reference/ui-pages.md](docs/developer/reference/ui-pages.md).

### Sign-up: by invite, or open to anyone

Registration is closed by default: `POST /api/auth/sign-up` answers 404 and
the sign-in screen shows no link. To let invited people create accounts:

1. In Supabase, open Authentication → Sign In / Providers and turn **off**
   "Allow new users to sign up". Without this, anyone holding your public anon
   key could register directly against Supabase and then log into finode.
   Users created by finode go through the admin API, which this switch does
   not block.
2. Add to `.env`:
   - `FINODE_SIGNUP_CODE` — an invite code of at least 16 characters, e.g.
     `openssl rand -base64 24`
   - `FINODE_SUPABASE_SERVICE_ROLE_KEY` — the `service_role` (or `sb_secret_…`)
     key from Project Settings → API Keys. It is a server-side secret: it is
     only sent to Supabase's admin endpoint, never to browsers, and it must
     never be committed.
3. Restart (`docker compose up -d --build`) and share the code with the contacts
   you invite. They enter it on the app's Sign up screen along with an email and password
   (min. 8 characters); accounts are created pre-confirmed (no email
   verification) and the user is signed in immediately.

To let **anyone** sign up (what the app stores expect of a published app), with an address they prove is theirs:

1. In Supabase, set up email sending (Authentication → Emails → SMTP Settings; the built-in sender is for testing only),
   and in Authentication → Sign In / Providers turn **on** both "Allow new users to sign up" and "Confirm email".
   finode asks Supabase before each sign-up and refuses (503, with a line in the log) while either is off.
2. In Authentication → Emails, make the "Confirm signup" template show the code instead of a link, e.g.
   `<p>Your finode code is <strong>{{ .Token }}</strong></p>`.
3. Set `FINODE_OPEN_SIGNUP=true` and `FINODE_MAX_USERS` (below), and restart. No invite code is asked for any more. The
   person types their email and password, then the code from the email, and is signed in. Turn `FINODE_TEST_NOTICE` off.

`FINODE_MAX_USERS` (default 10, you included; 0 = no limit) closes sign-up once that many contacts have an account.

With the service key set, contacts can also delete their own account (Settings › Your data › Delete my account): their data is erased and their Supabase login removed. Without it only "Erase my books" is offered.

Sign-in and sign-up attempts are rate limited per address (see `.env.example`), and each person has limits on accounts and transactions so nobody can fill the database.

To close sign-up again, remove `FINODE_SIGNUP_CODE` and restart. Code
guesses are slowed per address (`FINODE_SIGNUP_ATTEMPTS`), but the code must
still be long and random. There is no email verification; password reset is
below.

The browser keeps the Supabase tokens in `HttpOnly`, `SameSite=Lax` cookies;
the app's JavaScript never sees them. The JSON API takes either those cookies
(the app: a change must also send `X-Finode: 1` from the API's own address) or
an `Authorization: Bearer` token (scripts). Behind HTTPS, set
`FINODE_COOKIE_SECURE=true`.

## Docker deployment

`compose.yaml` runs finode behind an existing [Traefik](https://traefik.io)
reverse proxy, using Supabase Postgres as the database. The app and the API share
one address: Traefik sends `/api`, `/mcp`, `/.well-known` and the API docs to
the `app` service and every other path to the `web` service (the built app).

1. Copy `.env.example` to `.env` and fill it in:
   - `FINODE_DATABASE_URL` — the Supabase **session pooler** connection string
     with the psycopg driver, e.g.
     `postgresql+psycopg://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres`.
     Avoid the transaction pooler (port 6543), which does not support the
     prepared statements psycopg uses, and the direct `db.<ref>.supabase.co`
     host, which is IPv6-only and unreachable from Docker's default networks.
   - `FINODE_SUPABASE_URL`, `FINODE_SUPABASE_ANON_KEY`
   - `APP_DOMAIN` — the public host name of finode (the app, the API and `/mcp`
     for assistants). Point an `A` record for it at the server; Traefik gets
     its certificate.
   - optionally `TRAEFIK_NETWORK` (default `proxy`), `TRAEFIK_ENTRYPOINT`
     (`websecure`), `TRAEFIK_CERTRESOLVER` (`le`) and `WEB_CONCURRENCY` (`2`)
2. Build, migrate and start:

   ```bash
   docker compose up -d --build
   ```

   The one-off `migrate` service runs `alembic upgrade head`; the `app`
   service starts only after it succeeds. The app publishes no ports — it is
   reachable only through Traefik on the external proxy network, with secure
   cookies enabled. The `web` service serves the built app
   (`frontend/Dockerfile`, nginx); it holds no settings and calls `/api` on
   its own address. `scripts/check-web-image.sh` builds that image and checks
   what it serves.

Day-to-day:

```bash
docker compose logs -f app            # follow application logs (what is in them: docs/developer/reference/observability.md)
docker compose run --rm migrate       # run migrations on their own
git pull && docker compose up -d --build   # deploy a new version
```

To be able to go back, tag the running images first
(`docker tag finode:latest finode:pre-trial`, and the same for `finode-web`);
going back is then `docker tag finode:pre-trial finode:latest && docker compose up -d --no-build app`
(and `web`).

The API's image (`backend/Dockerfile`, built from `backend/`) installs dependencies from `uv.lock`, runs as
an unprivileged user and has a health check on `/api/auth/options`. `backend/.dockerignore` keeps `.env`,
local databases and tests out of it.

### Privacy, help and deleting an account

`/privacy`, `/help` and `/delete-account` are open to anyone. Set `FINODE_OPERATOR_NAME` (you or your company) and
`FINODE_SUPPORT_EMAIL` (a public address) so they say who runs this finode and where to write. Read the policy before
you publish it: it is yours to stand by.

### Forgot password

Off until you set `FINODE_PASSWORD_RESET=true`, because Supabase must be able to send email first:

1. Supabase › Authentication › Emails › SMTP Settings: enable custom SMTP with your mail provider's host, port, user and password, and a sender address on your own domain (for Zoho Mail: `smtp.zoho.com` or `smtp.zoho.in` to match your data centre, port 465, the mailbox's full address, an app password).
2. Authentication › Emails › Templates › **Reset Password**: make the link `<a href="{{ .SiteURL }}/reset?token_hash={{ .TokenHash }}">Choose a new password</a>`. The Site URL (Authentication › URL Configuration) must be the public address of finode (`https://<APP_DOMAIN>`): the link opens the app's Reset screen. The OAuth Server's authorization path is `/oauth/consent` on the same address, the app's consent screen.
3. Set `FINODE_PASSWORD_RESET=true` and restart. The sign-in page then shows "Forgot your password?".

The link only opens a form; the token is spent when the new password is submitted, so mail scanners that open links cannot use it up. `/forgot` always answers the same whether or not the address has an account, and is rate limited (`FINODE_RESET_ATTEMPTS`).

### Watching it

finode can send its logs, traces and timings to Grafana Cloud (the free plan is enough), with a dashboard and emails when
it is down, failing, slow, short of disk or without a backup. Off until you set it up:
[Turning it on](docs/developer/reference/observability.md#turning-it-on).

### Backups

The `backup` service dumps the database (the `public` schema: everyone's books,
settings and tokens) every night at 03:00 (`BACKUP_TIME`, in `FINODE_TIMEZONE`, UTC when that is empty) into `./backups` as
`finode-<time>.sql.gz` and keeps 14 days. Each file is checked before it is
kept; a failed run is logged (`docker compose logs backup`) and leaves the
older files alone. Set `BACKUP_UID`/`BACKUP_GID` to your own (`id -u`, `id -g`)
so you own the files. Logins live in Supabase Auth and are not in the dump.

#### A copy off the server

A dump on the same machine does not survive losing the machine. Once `.env` says
where, each night's dump is also encrypted with [restic](https://restic.net) and
stored somewhere else, for as many days as the dumps are kept. Any storage with an
S3 address will do; choose one that is not the company your server is with.
Backblaze B2 gives the first 10 GB for free:

1. At backblaze.com, make an account and choose its region (it can't be changed
   later). Create a bucket: private, and under **Lifecycle Settings** "Keep only
   the last version of the file", so that what is deleted is really gone. Note
   its endpoint (`s3.<region>.backblazeb2.com`).
2. Under **Application Keys**, add a key for that bucket only, with read and write
   access. It is shown once.
3. Make the password with `openssl rand -base64 32` and **save it, the key and the
   repository's address in your password manager**. Without the password nobody can
   read the copies, you included, and the server may be what you lost.
4. In the server's `.env`:

   ```
   RESTIC_REPOSITORY=s3:https://s3.<region>.backblazeb2.com/<bucket>
   RESTIC_PASSWORD=<the password>
   AWS_ACCESS_KEY_ID=<keyID>
   AWS_SECRET_ACCESS_KEY=<applicationKey>
   ```

5. Start it and take the first one now:

   ```bash
   docker compose up -d --build backup
   docker compose run --rm -e BACKUP_ONCE=1 backup     # says "copied off the server"
   docker compose run --rm --entrypoint restic backup snapshots
   ```

A copy that fails is logged as an error, and the dump on the server is kept either
way. Every night a fourteenth of what is stored is read back and checked. Whoever
gets into the server can also delete the copies, since it holds the key: download
one now and then.

To get the last copy back, on the server or on any computer with restic and the
same four settings:

```bash
docker compose run --rm --entrypoint restic backup dump latest finode.sql | gzip > finode-latest.sql.gz
```

#### Restoring

To restore into an empty Postgres (rehearsed against production data; the
restored row counts matched). On Supabase the `auth` schema already exists:

```bash
psql "$URL" -c 'drop schema public cascade'          # fresh database only
gzip -dc backups/finode-<time>.sql.gz | psql "$URL" -v ON_ERROR_STOP=1
```

A plain Postgres has no `auth.users`, so create a stand-in table with the
users' ids first or the foreign keys fail.

## Tests and code quality

From the repository root:

```bash
make test                      # the API's tests (about 1,300, a few minutes)
make test-browser              # the app's browser tests in Docker, after building it (FINODE_BROWSER=webkit for Safari's engine)
make lint                      # ruff over backend/ (make format fixes what it can)
make typecheck                 # pyrefly over backend/finode/ (under a second)
make frontend-check            # the app: ESLint, Prettier, tsc, Vitest, build, npm audit
make check                     # all of the above but the browser tests; `make help` lists every target
make hooks                     # install the pre-commit hook (ruff, pyrefly, ESLint, Prettier, file hygiene)
```

CI (`.github/workflows/ci.yml`) runs lint, types, the tests with coverage, the browser tests, the app's checks and both image builds on every push and pull request. See [docs/developer/conventions.md](docs/developer/conventions.md) for the rules and tool settings.

## Project layout

```
backend/                 the API (Python, uv)
├── finode/              the application package
│   ├── main.py          FastAPI app + router registration
│   ├── config.py        pydantic-settings (FINODE_* variables, the root .env)
│   ├── dependencies.py  engine, session, repositories and services per request
│   ├── auth/            who is calling: Supabase JWTs, the session cookies, sign-up, resets, OAuth consent
│   ├── models/          SQLModel tables
│   ├── schemas/         Pydantic request/response shapes
│   ├── repositories/    tenant-scoped persistence over a Session
│   ├── services/        ledger rules, balances, budget, reports
│   ├── routers/         the JSON API (views.py: one call per screen of the app)
│   └── mcp_server/      the MCP server for AI assistants
├── migrations/          Alembic migrations
├── tests/               pytest, by area (api, auth, budget, data, guards, ledger, mcp, migrations, contacts; e2e: browser)
├── scripts/             export_openapi.py (the schema the app's types come from)
├── pyproject.toml, uv.lock, alembic.ini, Dockerfile
frontend/                the app (React + TypeScript + Vite, npm; its own Dockerfile and nginx config)
ios/                     the iPhone app (Swift + SwiftUI; ios/README.md)
android/                 the Android app (Kotlin + Compose; android/README.md)
shared/                  files several of them read: icons, the API's schema, worked examples (shared/README.md)
docs/                    user guide, architecture, developer reference
scripts/                 browser tests in Docker, the web image check, the nightly backup and its check
compose.yaml, .env       production: the API, the app, migrations and backups behind Traefik
Makefile                 every task for both halves (`make help`)
```

## Configuration

Environment variables (or a `.env` file at the repository root, the one compose reads) override defaults:

- `FINODE_DATABASE_URL` — default `sqlite:///./finode.db`
- `FINODE_DATABASE_ECHO` — default `true`
- `FINODE_DATABASE_CONNECTIONS` — most database connections all server processes may hold together, default `12`
  (Supabase's session pooler allows 15 by default; `WEB_CONCURRENCY` processes share them equally)
- `FINODE_TIMEZONE` — the time zone "today" is read in, e.g. `Asia/Kolkata`; the server's own clock when empty
- `FINODE_SUPABASE_URL` — Supabase project URL, used to fetch JWKS for protected API routes
- `FINODE_SUPABASE_AUDIENCE` — expected JWT audience, default `authenticated`
- `FINODE_SUPABASE_ANON_KEY` — Supabase anon (public) key, used to sign people in
- `FINODE_OPEN_SIGNUP` — sign-up for anyone, finished with an emailed code (see above; default `false`)
- `FINODE_SIGNUP_CODE`, `FINODE_SUPABASE_SERVICE_ROLE_KEY` — enable invite-only sign-up (see above); both are optional
- `FINODE_COOKIE_SECURE` — set `true` when serving over HTTPS so session cookies are `Secure`, default `false` (compose sets it to `true`)

Keys without the `FINODE_` prefix (such as the compose settings above) are
ignored by the app, so one `.env` serves both.

## Schema changes

```bash
cd backend
uv run alembic revision --autogenerate -m "describe the change"
# review the generated file under backend/migrations/versions/
uv run alembic upgrade head
```

## Accounting model

- Accounts form a tree. Each user gets five system root accounts (`Assets`,
  `Liabilities`, `Equity`, `Income`, `Expenses`), created lazily on first
  access. Every other account must have a parent, and its type is that of its
  root ancestor. Roots cannot be renamed, moved, or deleted. `GET /api/accounts/`
  accepts `?type=<root name>` to filter by root.
- Account balances are derived from postings. They are not stored as an
  authoritative mutable column.
- Everything is kept in one currency per person (INR until changed in Settings; changing it relabels, it converts nothing). There are no assets of one's own, prices or conversions.
- Accounts that already have postings cannot gain sub-accounts.
- Transactions live at `/transactions/` and must contain at least two
  postings with total debits equal to total credits. The list is ordered
  newest first and supports `account` (including sub-accounts), `date_from`,
  `date_to`, `limit` and `offset`.
- Opening and direct balance adjustments are posted against a system equity
  account named `Opening Balances`, which cannot be renamed, moved, deleted,
  given sub-accounts or have its balance set directly.

## Other API endpoints

- `POST /api/envelopes/moves` — fill an envelope from Unallocated, move money between two, or take it back; `POST /api/envelopes/fill` fills several at once
- `GET /api/views/…` — what each screen of the app reads (Envelopes, one envelope, Accounts, Categories…)

Reopening accounts, an account's register, related entries and contacts are in the API too. The full list of routes, and what is left out on purpose, is in [docs/developer/api.md](docs/developer/api.md).
