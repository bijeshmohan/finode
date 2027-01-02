# Code map

Where everything lives, and where to start reading. For how the pieces fit together, read the [architecture overview](../architecture/overview.md) first.

## If you read only five files

1. `backend/finode/main.py` — what is wired together.
2. `backend/finode/dependencies.py` — how a request becomes "this user" with services attached.
3. `backend/finode/services/ledger/transaction.py` — the ledger rules (`_resolve` is the heart).
4. `backend/finode/services/budget/budget.py` — a month read through the envelopes (`BudgetService.view_with_days`).
5. `backend/finode/routers/views.py` with `frontend/src/features/accounts/AccountsPage.tsx` — one screen end to end: the view the server builds and the app that shows it.

## `backend/finode/` at the top level

| File | Job |
|---|---|
| `main.py` | creates the app, mounts routers, middleware, lifespan |
| `config.py` | `settings` (FINODE_* variables) |
| `dependencies.py` | database session, repositories and services per request (`DBSession`, `Accounts`, `Transactions`, …) |
| `auth/identity.py` | verifies Supabase JWTs for the JSON API and /mcp (`CurrentUser`, `require_authenticated_user`, `reject_app_token`); the app's cookie session and its write check (`require_cookie_session`, `check_app_request`) |
| `auth/session.py` | the Supabase session: password sign-in, refresh, the HttpOnly cookies and the middleware that sends refreshed ones |
| `auth/signup.py`, `auth/open_signup.py`, `auth/reset.py` | invite-only sign-up; open sign-up with an emailed code; forgotten passwords |
| `auth/flows.py` | the sign-in rules (limits, checks, messages) behind `/api/auth` |
| `auth/oauth.py` | talking to Supabase's OAuth server for the consent step |
| `category_icons.py` | the fixed set of icons a category picks from, and their colours (held equal to `shared/icons/category-icons.json`) |
| `feedback.py` | the Send feedback mail link |
| `clock.py` | `local_today()` and friends; never call `date.today()` |
| `currencies.py` | the currency list with decimals and signs |
| `formatting.py` | an amount in words for the few sentences the server writes (`money`, `grouping_for`, `group_digits`) |
| `framing.py` | `NoFraming`: every answer forbids being shown in another site's frame |
| `observability/` | the log (`logs.py`), its line per request (`requests.py`, `current.py`), what it says when something is refused (`refusals.py`) and OpenTelemetry (`telemetry.py`); [observability](reference/observability.md) |
| `limits.py`, `ratelimit.py` | per-person caps; slowing sign-in guessing |
| `version.py` | the version from `pyproject.toml` |
| `tags.py` | what a tag may be called, and reading `#tags` out of a note (older backups, and the assistant's notice when a note holds one) |

## Layers

| Folder | One line |
|---|---|
| `models/` | SQLModel tables: `book` (the set of books a ledger is kept in), `account`, `transaction` (+ `Posting`), `category` (what a category is called and looks like: the row itself is an account), `envelope` (envelopes, moves and legs), `contact` (contacts, shared bills and what is owed), `tag` (tags and the entries that carry them), `profile`, `api_token`, `oauth_grant`, `auth` (mirror of Supabase `users`), `sync` and `sync_triggers` (the change feed for the phones and what writes it), `utils` (timestamps, the `Amount` column type) |
| `schemas/` | Pydantic shapes per entity: `*Base`, `*Create`, `*Read`, `*Update` |
| `repositories/` | tenant-scoped queries; `cache` remembers reads for one request (dropped on any write) |
| `services/` | the business rules, in groups (below) |
| `routers/` | the JSON API (`/api`, all of it listed in [api.md](api.md)): `accounts`, `categories`, `envelopes`, `contacts`, `transfers`, `settlements`, `transactions`, `tags`, `profile`, `sync` (the phones' change feed), `crashes` (crash reports from the apps), `health`, `data` (also Erase and Delete my account), `auth` (sign-in for the finode app), `assistants` (tokens, connected apps, consent), `entries` (the Add screen's save), `views` (one screen of the finode app per call: Envelopes, Transactions, a transaction's details, the Add screen and its related picker, Accounts, Categories, To sort, the to-do bell, Coming up, Contacts, a contact and their entries, the opening balance form; Home for the phones' widgets); `contact_utils` is what the contacts routes share (the retry header, how a refusal is answered) |
| `mcp_server/` | `transport` (auth, rate limit), `tools`, `accounts` and `categories` (name lookup), `context` |
| `ledger/` | journal format parser and writer (import and export) |

### The groups of `services/`

A group uses only the ones named here, never the other way round (`backend/tests/guards/test_service_groups.py`). A new service goes into the group it is about.

| Group | What is in it | Uses |
|---|---|---|
| `ledger/` | `account`, `account_types`, `account_tree`, `category`, `categorise`, `transaction`, `cards` (a card's statement and due dates), `envelope_split` (how an entry's money that left the budget is split across envelopes), `splits` (sharing out an amount), `net_worth`, `report`, `profile`, `row_icon`, `simple` | nothing |
| `budget/` | `envelope`, `budget` (a month read through the envelopes), `coming_up` (entries dated ahead) | `ledger` |
| `contacts/` | `contact`, `contact_errors`, `contact_summary`, `transfer`, `expense_sharing`, `income_sharing`, `settlement`, `obligation`, `netting` (nobody is owed both ways) | `ledger` |
| `pages/` | what each screen reads: `home`, `accounts_view`, `categories_view`, `budget_view`, `contacts_view`, `coming_up_view`, `transaction_rows` (how every list's rows read), `pickers`, `todo` (the to-do bell) | `ledger`, `budget`, `contacts` |
| `entries/` | saving an entry from a form: `entry`, `entry_share`, `entry_form` (where the form starts), `payee_suggestions`, `validation` | `ledger`, `contacts`, `pages` |
| `data/` | `backup`, `data` (import and export), `erase`, `cash_flow` and `flatten` (older files) | `ledger`, `contacts` |
| `sync/` | `sync` (the change feed), `phone` (the changes a phone sends) | `ledger`, `budget`, `contacts`, `entries` |
| `access/` | `api_token`, `oauth_grant` | nothing |

## Tests

| Where | What |
|---|---|
| `backend/tests/conftest.py` | fresh in-memory SQLite per test, dependency overrides, fixtures (`client`, `root_accounts`, `account`, `expense_account`, `svc`, …) |
| `backend/tests/books.py` | categories in tests: what used to be an Expenses or Income account is a category (`post_account`, `into`, …) |
| `backend/tests/svc.py` | `services(session, user=…, origin=…)` and `plain(model)`: call the services directly without HTTP |
| `backend/tests/guards/test_isolation.py` | person B tries to reach person A's data by every route; classifies every route |
| `backend/tests/guards/test_query_counts.py` | statement counts of the views must not grow with the data |
| `backend/tests/data/test_backup.py` | round-trips a ledger that uses every feature |
| `backend/tests/guards/test_sync_coverage.py`, `test_closed_tables.py` | every table is synced to the phones or left out for a reason; every table has row level security on |
| `backend/tests/worked/` | whole sets of books and what every page answers on them: the examples in `shared/examples/worked/` the phone apps are held to (`make worked-examples` writes them again) |
| `backend/tests/<area>/` | per-feature tests by area: `api/` (routes and views), `auth/`, `budget/` (envelopes, categories, reports), `data/` (backup, import, erase, limits), `ledger/`, `mcp/`, `contacts/`, `observability/` (logs, traces and what must never be in them), `migrations/` (one per migration that moves data) |
| `backend/tests/guards/test_compose_routes.py` | the one address: Traefik's two routers, the service worker's denylist and the browser tests' server agree |
| `backend/tests/mcputil.py` | helpers to talk to `/mcp` in-process |
| `backend/tests/e2e/` | Playwright tests of the app in a real browser (`server.py`: the built app and the API on one address; fixtures `page`, `signed_in_page`, `api`, `books`) |

## `frontend/` (the finode app)

| Where | What |
|---|---|
| `src/app/` | the router (`router.tsx`), the layout (tab bar, sidebar), page motion, the offline banner, the page shown after a crash. It alone may use the features |
| `src/hooks/` | what any screen may ask for: the session and today (`session.tsx`), the currency (`currency.ts`), toasts, going back (`trail.tsx`), the tab's title, whether the device is online, crash reports (`crashes.tsx`), where the bar's "+" starts an entry (`newEntry.tsx`: an account's, a category's, an envelope's or a tag's page points it there), what the server offers (`options.ts`) |
| `src/api/` | `schema.d.ts` (generated from `shared/api/openapi.json`, which `backend/scripts/export_openapi.py` writes), the typed client (`client.ts`), the query client, `useApi()`, `views.ts` (`VIEWS`, the key every view's cached answer starts with), `messages.ts` (what a person reads when a call fails) |
| `src/components/` | the shared parts: `Icon` (`shared/icons/icons.json`), `Row`, `Sheet` (a bottom sheet that sits above the soft keyboard), `Chips`, `AmountField`, `PeriodBars` (the months, or a card's bills, as bars), `EmptyState`, `Figure` (a large amount with its currency), `PeriodLine` (the month and how much is in it, under a page's name), `BackLink`, `LoadsMore` (a list that loads as it scrolls), `CalcInfo` (the caret beside net worth and the sum behind it), `Menu` (the "…" menu), `Page.module.css` (the title row, hero, back link, section heads, empty state, add row), `Rows.module.css` (the named rows with a figure in one tile, the switcher bar, the way back), `Forms.module.css` (the account, category, envelope, contact and opening balance forms), `TestNotice`; `entries/`: entries wherever they are listed (`TransactionList`, `RegisterList` for an account's, a category's or an envelope's own page, `TransactionSheet` with its `Slip`, the split editor, `useOpenEntry`); `lines/`: the Add screen's rows (`Lines` with its `RowAmount`; the `Picker` and `QuickAdd` sheets; `DateChip`, `PayeeField`; `kinds.ts`, `rows.ts`, `layout.ts`; `Form.module.css`, the form's look) |
| `src/features/` | one folder per area, none using another (ESLint holds it: `components/`, `hooks/`, `lib/` and `api/` use no feature, and only `app/` uses them all): `auth/` (sign in, sign up, forgotten password, reset, and their shared parts); `envelopes/` (the Envelopes page, an envelope's page, its form, Fill, Move and Merge); `sort/` (To sort: what waits for a category or an envelope); `transactions/` (the Transactions page and its Filter sheet); `accounts/` (the Accounts page, an account's page with its bill, the account form); `categories/` (the Categories page, a category's page, the category form); `budget/` (Coming up); `entry/` (Add and Edit around the shared rows of `components/lines`: related, tags, sharing with contacts (`share.ts`, `ShareEditor`, `SharePreview`, `ContactsSheet`)); `todo/` (the to-do bell in the top bar and the sidebar, and its sheet with each fix); `tags/` (the Tags page and a tag's sheet); `contacts/` (the Contacts list, a contact's page with its entry sheet and menu, the contact form, forgiving a debt and the opening balance form); `settings/` (Settings, Your data with the import and restore previews, AI assistants with the token form, its setup and `CopyButton`); `consent/` (the consent screen of "Sign in with finode"); `legal/` (Privacy policy, Help, Delete my account) |
| `src/lib/` | `amount.ts` (typing amounts), `money.ts` (writing them), `split.ts` (what is left to allocate on a side: the app's only arithmetic on money, with big.js), `dates.ts` (writing days), `tags.ts` (what a tag may be called), `safeNext.ts`, `theme.ts` (the light or dark look kept in this browser) |
| `src/styles/` | `tokens.css` (every colour, light and dark; `tokens.test.ts` holds the dark blocks equal and the greys readable), `base.css`, the font |
| `scripts/` | `check-api-types.mjs`, `css-module-types.mjs` (exact types for each CSS module) |

## `android/` and `ios/` (the phone apps)

Both are laid out alike (Apple's folders are capitalised) and share no code. Each folder's `README.md` says how to build it.

| Where | What |
|---|---|
| `android/app/src/main/java/app/finode/`, `ios/Finode/` | the app |
| `ui/<area>` | the screens: `accounts`, `categories`, `contacts`, `entry`, `envelopes`, `settings`, `tags`, `transactions`, with `app` around them (the bar, the side panel, sign-in, the app lock's page) and `components` for what several draw with |
| `data/api`, `data/auth` | the API and the kept sign-in |
| `data/books` | the books kept on the phone: what every page answers from them, and the changes waiting to be sent ([sync](reference/sync.md)) |
| `android/app/src/test/`, `ios/FinodeTests/`, `ios/FinodeWidgetsTests/`, `ios/FinodeUITests/` | the tests, the whole-app ones (`…JourneyTest`, `…Journey`) included; each `README.md`, "Checks" |
| `entry`, `money`, `remind` | the rules of an entry's form, writing amounts and days, bill reminders |

## `shared/`

Files that more than one of the apps and the server read: the icons, the currencies, the API's schema and the worked examples. [`shared/README.md`](../../shared/README.md) lists who reads what.

## Scripts and ops files

| File | Job |
|---|---|
| `scripts/db-backup.sh`, `scripts/backup.Dockerfile` | nightly `pg_dump` in the `backup` service, and its encrypted copy elsewhere; `scripts/check-backup.sh` takes one and restores it |
| `scripts/browser-tests.sh` | runs the browser tests in Playwright's container |
| `scripts/check-web-image.sh` | builds the app's image and checks what it serves (deep links, caching, 404s, headers, no address of ours built in, no secrets) |
| `scripts/grafana.sh` | puts the dashboard and the alerts of `observability/` into your own Grafana |
| `scripts/app-icon.py` | draws the app icon in every size the apps need |
| `compose.observe.yaml`, `observability/` | the collector that sends logs, traces and metrics on, the dashboard and the alerts ([observability](reference/observability.md)) |
| `backend/Dockerfile`, `compose.yaml` | the API's image and the `migrate`, `app`, `web`, `backup` services (Traefik: the API's paths to `app`, the rest of the address to `web`) |
| `frontend/Dockerfile`, `frontend/nginx.conf` | the app's image (the `web` service): built with Node from the repository root (it reads `shared/icons/`), served by nginx |
| `backend/scripts/export_schema_docs.py` | draws [the database schema](reference/schema.md) from the models (`make schema-docs`) |
| `backend/migrations/` | Alembic (`versions/` holds one file per schema change) |

## Finding your way by task

| I want to… | Start at |
|---|---|
| change a ledger rule | `services/ledger/transaction.py::_resolve`, then add a test and keep `trial_balance().balanced` |
| add or change what a category is, or how a line gets one | `services/ledger/category.py`, `repositories/category.py` (`CategoryRepository.present`), `TransactionService._fill_accounts`, `TransactionRepository._line_accounts` |
| change what an entry does to the envelopes | `services/ledger/envelope_split.py`, `TransactionRepository`, `backend/tests/budget/test_budget_ledger.py` |
| change what a month of the budget shows | `services/budget/budget.py`, `services/budget/envelope.py`, `backend/tests/budget/` |
| add a screen | a view in `routers/views.py` built in `services/pages/`, classified in `backend/tests/guards/test_isolation.py` and held in `backend/tests/guards/test_query_counts.py`; `npm run gen:api`; a route in `frontend/src/app/router.tsx` and a folder in `frontend/src/features/` |
| add an MCP tool | `mcp_server/tools.py` (add to `READ_TOOLS`, `WRITE_TOOLS` or `MANAGE_TOOLS`), update `INSTRUCTIONS` if a rule changed; a read tool also gets a call in `backend/tests/mcp/test_mcp_smoke.py` |
| add a setting for each person | a column on `profiles`, a migration, a field on `ProfileUpdate`, a row on `features/settings/SettingsPage.tsx` |
| add a table | model, migration, backup + `backend/tests/data/test_backup.py`; it has a `user_id` column so erasing finds it; row level security in the migration; `SYNCED` in `models/sync_triggers.py` or a reason in `test_sync_coverage.py` |
