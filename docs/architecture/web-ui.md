# The app

finode's UI in the browser is **the finode app**: React + TypeScript, built with Vite, in `frontend/`. It is static files served by the `web` container (nginx) on the same address as the API, and it talks to the server only through the JSON API (`/api`). It replaced the server-rendered pages on 2026-11-17 (see [removed.md](../developer/reference/removed.md)); the rules for working on it are the UI section of `AGENTS.md`. The iPhone and Android apps are separate, native ones ([ios](../../ios/README.md), [android](../../android/README.md)).

## Where things are

| What | Where |
|---|---|
| Routes, the layout, the offline banner | `frontend/src/app/` (`router.tsx`, `Layout.tsx`, `Offline.tsx`) |
| The session and today, the currency, toasts, going back | `frontend/src/hooks/` (`session.tsx`, `currency.ts`, `toast.tsx`, `trail.tsx`, …) |
| The API client | `frontend/src/api/` (`schema.d.ts` generated from `shared/api/openapi.json`; `client.ts`, `useApi()`; `messages.ts`) |
| The shared parts | `frontend/src/components/` (`Row`, `Sheet`, `Chips`, `PeriodBars`, `Figure`, `CalcInfo`, `AmountField`, `EmptyState`, `Icon`; `lines/`, the Add screen's rows; `entries/`, the lists of entries and an entry's sheet) |
| One folder per area | `frontend/src/features/` (`envelopes`, `sort`, `accounts`, `categories`, `tags`, `transactions`, `entry`, `contacts`, `budget` (Coming up), `todo`, `settings`, `consent`, `auth`, `legal` (the public pages)) |
| Writing amounts and days | `frontend/src/lib/` (`money.ts`, `amount.ts`, `dates.ts`, `split.ts`) |
| Colours, the base look, the font | `frontend/src/styles/` (`tokens.css`, `base.css`, `fonts/`) |
| What each screen shows | the server: `backend/finode/routers/views.py` (`/api/views/…`) built by `backend/finode/services/pages/` |

## The screens

```mermaid
flowchart LR
    Start["/"] --> Env["/envelopes"]
    Env --> One["/envelopes/{id}"]
    Env --> Sort["/envelopes/to-sort"]
    Bell["To-do bell"] --> Coming["/budget/coming-up"]
    Accounts --> Tx["/transactions"]
    Accounts["/accounts"] --> Acc["/accounts/{id}"]
    Cats["/categories"] --> Cat["/categories/{id}"]
    Settings --> Contacts["/contacts"]
    Tags["/tags"] --> Tx
    Settings --> Ass["/profile/assistants"]
    Settings --> Dat["/profile/data"]
```

The bottom tab bar on phones is Envelopes, Accounts, Categories and Tags with the "+" docked in the middle (nothing floats over the page); from 60rem a fixed sidebar replaces it. Transactions has no tab: it is reached from "All transactions" on Accounts and from the sidebar, which has Contacts too. Each screen is described in [ui-pages.md](../developer/reference/ui-pages.md).

## How a screen gets its data

```mermaid
sequenceDiagram
    participant S as Screen (React)
    participant Q as TanStack Query
    participant A as /api/views/… (FastAPI)
    participant V as services/pages/
    S->>Q: useQuery(["views", "categories", tab])
    Q->>A: GET /api/views/categories?tab=… (session cookie)
    A->>V: build the screen: rows, totals, words, signs
    V-->>A: one answer
    A-->>Q: JSON
    Q-->>S: render (cached; shown at once next time)
```

1. **A screen reads one view.** `/api/views/…` answers what one screen shows in one call, worked out by the server (`services/pages/`; how an entry's row reads is `transaction_rows.py`): what a row is called, its second line, which way the money went, a month's totals. The app does no ledger arithmetic; its only sums on money are the Add screen's (`lib/split.ts`: what is left to allocate, what its envelopes can cover, typed rows scaled to the person's share).
2. **A change goes through the API** (`/api/entries`, `/api/envelopes/moves`, …) with `X-Finode: 1` from the app's own address; on success every cached view (key prefix `["views"]`) is refreshed, so no screen shows stale books.
3. **A refusal** shows the server's own words beside the form, which is never cleared; a lost connection or a server failure says so in plain words (`api/messages.ts`).

## Conventions you will meet

- **Phones first.** Text inputs at 16px or more so iOS does not zoom; our own chips and sheets over native pickers (except the month and date pickers laid over our chips).
- **Cards.** A list whose rows open something sits in a card: one per day in transaction lists, one per type on Accounts, one per section in Settings.
- **Tokens only.** Colours come from `tokens.css`; both dark blocks define the same tokens (a test compares them). On an amount green is only money in and red only a real negative.
- **Amounts are strings** end to end, never `Number`. Typing cleans them (`lib/amount.ts`), writing groups them (lakhs and crores for INR), and the server checks again.
- **Today is the server's** (`useToday()`, in `FINODE_TIMEZONE`), never the device's clock.
- **Offline** (the web; the phone apps work without a connection). A banner says so, and a page not read yet says it opens by itself once the connection is back; nothing is saved until the connection is back (there is no offline queue).
- **Updates.** The service worker fetches a new version in the background and puts it in once the page is hidden, so an open screen never reloads under someone typing. It leaves every API path to the network.

## Tests for the app

Vitest tests sit beside each component and run in `npm run check`. What needs a real browser is in `backend/tests/e2e/` (Playwright): `backend/tests/e2e/server.py` serves the built app and the API on one address with an in-memory database, only Supabase stood in for; the fixtures are `page`, `signed_in_page`, `api` and `books`. Run them with `scripts/browser-tests.sh` (`FINODE_BROWSER=webkit` for the closest to iOS Safari).

Next: [The design system](design.md).
