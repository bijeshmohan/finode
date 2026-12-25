# MCP server and authentication

finode has four ways to prove who you are, and each one reaches only the door it is meant for.

| Credential | Used on | Issued by |
|---|---|---|
| Login **cookies** (`finode_access`, `finode_refresh`) | the finode app | finode, after a Supabase password sign-in |
| A Supabase **bearer token** | the JSON API (scripts, the native iOS and Android apps) | Supabase; the native apps get theirs from `/api/auth/token` |
| A **personal access token** (`fin_…`) | `/mcp` only | finode, on `/profile/assistants` |
| An **OAuth access token** for a connected app | `/mcp` only | Supabase's OAuth server |

Identity itself is **Supabase Auth**; finode stores no passwords. The ledger data lives in the same Supabase Postgres.

## Signing in to the app

`backend/finode/auth/session.py` signs people in through Supabase's password grant and keeps the tokens in `HttpOnly` cookies (path `/`; `Secure` when `FINODE_COOKIE_SECURE` is true). The app's JavaScript never sees a token.

```mermaid
sequenceDiagram
    participant B as The app (browser)
    participant F as finode API
    participant S as Supabase Auth
    B->>F: POST /api/auth/sign-in (email, password; X-Finode: 1)
    F->>S: password grant
    S-->>F: access + refresh tokens
    F-->>B: Set-Cookie finode_access, finode_refresh
    B->>F: GET /api/views/home (cookies)
    F->>F: require_authenticated_user verifies the JWT against Supabase's keys
    alt access token expired
        F->>S: refresh with the refresh token (once per request)
        S-->>F: new tokens
        F-->>B: new cookies (refreshed_cookies_middleware)
    end
```

`require_authenticated_user` takes a bearer header or, without one, the session cookie (`auth.token_from_cookies`, which refreshes an expired access token), so the repositories stay scoped to the user either way.

- **Reads** with the cookie need nothing more.
- **Changes** with the cookie (any method but GET, HEAD, OPTIONS) need `X-Finode: 1` and an `Origin` equal to the address the request came in on (`auth.check_app_request`: its scheme and host, which uvicorn takes from Traefik with `--proxy-headers`). The app and the API share that address, so there is no CORS at all: another site can send neither our origin nor, without a preflight nobody answers, the header. Bearer requests skip both checks: a token is not something a browser attaches by itself.
- **Cookie only** (`auth.require_cookie_session`): what a token alone must never do, such as minting tokens, connecting apps, consenting for an assistant or erasing the books, refuses a bearer header even alongside a cookie.
- A connected app's token (`client_id` claim) is refused in a cookie as anywhere outside `/mcp`.

## Signing in to the native apps

The native iOS and Android apps run outside the browser, so the cookies and the origin check do not fit them. `POST /api/auth/token` takes the same email and password through the same flow and rate limit as `/api/auth/sign-in` (`flows.password_sign_in`) and answers the Supabase session itself, setting no cookie. The app keeps it in the phone's secure storage (Keychain, Android Keystore), sends `Authorization: Bearer <access_token>`, and renews it with `POST /api/auth/token/refresh` (`flows.refresh_sign_in`), keeping the rotated refresh token; a spent one answers 401 `code: session-ended`. Signing up works the same way: `POST /api/auth/token/sign-up` runs the same sign-up and answers the new session, or, where sign-up is open, `check_email`; `/api/auth/token/sign-up/confirm` then gives the session. None of these routes reads a cookie, so none needs the app's header. What needs the cookie session stays out of the native apps' reach.

Sign-up is closed, by invite or open. **Open** (`FINODE_OPEN_SIGNUP`, `backend/finode/auth/open_signup.py`): Supabase makes an account nobody can sign in to and emails a code; entering it confirms the address, sets the password typed with it (whoever typed the address first may not be its owner, and Supabase would keep their password) and signs in. finode refuses to start one while Supabase would let people in unconfirmed. **By invite** (`backend/finode/auth/signup.py`): the invite code is compared in constant time and users are created, already confirmed, through Supabase's admin API with the **service key**. That key must stay server-side: never render it, log it or send it to a browser. Password reset (`backend/finode/auth/reset.py`, `/api/auth/forgot`, `/api/auth/reset`) is off unless `FINODE_PASSWORD_RESET=true`. Sign-in and sign-up attempts are slowed per address by the in-memory limiter in `backend/finode/ratelimit.py`.

## The MCP server

`backend/finode/mcp_server/` serves an MCP server at `/mcp` (Streamable HTTP) built on the official `mcp` SDK. It is **stateless with JSON responses**, so any worker can answer any request. It is a plain ASGI route added in `backend/finode/main.py`; `lifespan` starts the SDK's session managers.

| Module | Job |
|---|---|
| `transport.py` | `MCPEndpoint`: check the bearer token, rate-limit it, pick the server for its scope, serve the protected-resource metadata |
| `context.py` | `services()`: build the services for the token's user, the way `dependencies.py` does for an API request |
| `tools.py` | the tools, the instructions text, the prompt |
| `accounts.py` | `AccountIndex.find`: turn `Assets:Bank:HDFC`, or a unique end like `HDFC`, into an account and explain ambiguous or unknown names |

### Tools

The read tools (`READ_TOOLS`): `list_categories` (the categories with ids, names and kind: spending ones are what the budget plans against, earning ones label income; `category` on `record_transaction` and `record_transactions`, and on a `record_split` row, takes a name such as `EMI` or `Groceries`, and a row may name only a category instead of an account; `spending_breakdown` is by category). The money-moving tools (`record_transaction`, `record_split`, `record_transactions`) take an account path or a category (`Expenses:Groceries`, `Groceries`, or its id); the line then posts to Expenses with that category, and a name that fits an account and a category, or several, is refused until given in full. The account tools (`update_account`, `close_account`, `merge_accounts`) take accounts only,  `list_tags` (the tags in use with their counts; tags are their own tables since 2026-10-26, see the ledger page; `search_transactions` takes `tag` and every transaction reads back `tags`), `check_balance` (a statement's balance against the books on the same day: whether they agree, the difference and the recent entries, marking those exactly as large as the difference; nothing is changed), `payee_defaults` (how the user usually books a payee: the newest simple entry's accounts, its kind, the use count and other routes; `TransactionService.payee_routes` works this out; the Add screen's payee chips suggest names only and do not use it), `get_status` (access level, currency, today, size and last change of the books, room left today), `get_overview`, `list_accounts`, `get_account`, `search_transactions`, `get_transaction`, `spending_breakdown`, `check_books`, `get_envelopes`, `get_envelope`, `get_card_bill` (a card's bill from its statement and due days). Accounts, postings and budget lines carry their ids (an id survives a rename, a path does not); `list_accounts` also gives the root, `account_kind` (Cash, Credit, Reserve or Loan), and details, in the person's order of the types; `search_transactions` filters by payee and kind, pages with `offset`, and answers `count`, `spent`, `earned`, `transferred` (and `account_net_change`) over every match.

Thirteen tools usable only at the `manage` level (`update_envelope` and `merge_envelopes` for envelopes; `update_category`, `close_category`, `reopen_category` and `merge_categories` join the tag and account tools below; `create_category` is a write tool) (`MANAGE_TOOLS`; they are listed at every level but refuse below it): `rename_tag`, `merge_tags` and `delete_tag` (`TransactionService.rename_tag` / `merge_tags` / `delete_tag`; renaming into an existing tag is a merge, deleting takes the tag off its entries and keeps them) and four account tools: `update_account` (rename, note, move, budget flag; the id never changes, only the path), `close_account`, `reopen_account` and `merge_accounts` (`AccountService.merge`: one plain account becomes part of another, see below; `dry_run` works at every level). They call the same `AccountService` methods as the API, so every rule applies (two levels, one root, unique names, the built-in groups untouched), and they never delete an account except by merging one away.

**Merging** (`AccountService.merge`, `POST /api/accounts/{account_id}/merge`): the source is folded into a target of the same top-level account that is open and can take postings. Its postings move (each entry records who did it in `updated_via`), shared bills are re-pointed, and the source is deleted for good. The budget plan belongs to categories, so an account merge moves none (`merge_categories` adds the folded category's planned amounts to the other's by month and answers `plan_months_moved`). It is one database transaction, and it is refused when an entry or rule has both accounts on opposite sides, when only one is part of the budget, or for built-in groups, roots and Opening Balances.

The write tools (`WRITE_TOOLS`): `record_transaction`, `record_split`, `record_transactions` (up to 50 entries as one: `TransactionService.record_batch` checks every entry first and names each one at fault, then saves all in one database transaction or none; entries whose source and reference are already recorded are skipped, so a batch can be sent again; the limits are checked for the whole batch; `dry_run` shows it first), `update_transaction`, `delete_transaction` (marked destructive), `create_account`, `create_category`, `fill_envelope`, `move_envelope_money` (the monthly budget's `get_budget`, `assign_to_category`, `move_budget_money` and `copy_budget_from_previous_month` went with classic envelopes, 2026-12-19). `record_transaction`, `record_split`, `record_transactions` and `update_transaction` take `tags` (a list of names; `update_transaction` also `add_tags` and `remove_tags`, and a `#word` in a note gets a `notice` instead of being read), and `record_transaction`, `record_split` and `update_transaction` take `related_to` (an earlier transaction's id; an empty string removes the link on update) and `source`, `external_id` and `source_url` (where the entry came from; recording the same source and reference again returns the existing entry with `already_recorded: true`, the same reference with different content is an error; an empty string clears them on update). `search_transactions` filters by `source` and `external_id`. The five tools that record, change or delete transactions take `dry_run` (`TransactionService.preview_create` / `preview_update` / `preview_delete`, which share their checks with the real calls through `_check_new` and `_check_update`); `tools._refused` lets a dry run through on a read-only connection and refuses every other call.

One prompt, `monthly_review`. Assistants can create accounts and categories; only the `manage` level may change them, and no level deletes one (except by merging it away). Amounts go out as strings. A service error becomes a `ToolError` with the service's message. `INSTRUCTIONS` in `tools.py` must be kept in step with the ledger rules.

There are **three access levels** (`TokenScope`: `read`, `write`, `manage`; `manage` is write plus changing accounts, migration `d3f5b7c9e1a2`, and nobody has it until they choose it). Each level gets its own server (`SERVERS`, `build_server(access)`) with instructions that say what it may do. A tool a connection may not use is still listed but only refuses, telling the assistant which level the user must allow under Settings › AI assistants: the write tools refuse on a **read-only** connection (except `dry_run=true`), the account-changing tools (`MANAGE_TOOLS`) refuse on anything below `manage`.

### Origin

Transactions record who made them (`created_via` / `updated_via`: `web` for the app, `api` for a request with its own bearer token, `import`, `mcp:<token name>`; `recurring` on entries from before 2026-12-22, when finode kept recurring transactions). The list marks entries made or changed by an assistant, and the details sheet says who added and last changed it.

## Phase 1: personal access tokens

Users create and revoke tokens on `/profile/assistants`, choosing read-only, read & write or read, write & manage accounts. Only a sha256 of the `fin_…` secret is kept, plus a display prefix; the secret is shown once. A token works **only on `/mcp`**, never on the JSON API, and cannot manage tokens. There is a per-token, per-process rate limit (`FINODE_MCP_RATE_LIMIT` a minute).

## Phase 2: OAuth for claude.ai and other connectors

Supabase's OAuth 2.1 server registers the apps, runs the sign-in and issues their tokens; **finode never issues tokens**.

```mermaid
sequenceDiagram
    participant C as Connector (e.g. claude.ai)
    participant F as finode /mcp
    participant S as Supabase OAuth server
    participant U as User in browser
    C->>F: request without a token
    F-->>C: 401 + WWW-Authenticate with resource_metadata
    C->>F: GET /.well-known/oauth-protected-resource
    F-->>C: names Supabase as the authorization server
    C->>S: register (dynamic client registration) and start authorization
    S-->>U: redirect to finode /oauth/consent?authorization_id=…
    U->>F: signed in? choose read-only, read & write or manage accounts
    F->>S: approve (with the user's own session token)
    F->>F: store the choice in oauth_grants (user + client_id)
    S-->>C: access token (JWT with client_id)
    C->>F: /mcp with the token
    F->>F: JWT verifies against Supabase keys AND has client_id AND matches a non-revoked grant
```

Details that matter:

- The scope (read or write) is stored by finode in `oauth_grants`, because Supabase has no read/write scope.
- An ordinary sign-in token has no `client_id` and is **refused on `/mcp`**; conversely an app's token is refused by the JSON API (`auth.reject_app_token`), so it can never act as a full sign-in.
- Disconnecting an app (Settings › AI assistants) revokes the grant and asks Supabase to revoke the app's tokens.
- The consent screen is the app's `/oauth/consent`; a signed-out arrival signs in and comes back to it (`lib/safeNext.ts` keeps `next` inside the app), and the screen sends the browser only to the redirect Supabase checked.

## Isolation

Every query is filtered by the user. `backend/tests/guards/test_isolation.py` proves it: it gives person A a ledger that uses every feature, then person B tries every route, list, form field and assistant token to reach it. A new route cannot ship without being classified there.

Next: [Data and operations](data-and-ops.md).
