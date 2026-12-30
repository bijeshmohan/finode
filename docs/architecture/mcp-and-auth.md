# MCP server and authentication

finode has four ways to prove who you are, and each one reaches only the door it is meant for.

| Credential | Used on | Issued by |
|---|---|---|
| Login **cookies** (`finode_access`, `finode_refresh`) | the finode app | finode, after a Supabase password sign-in |
| A Supabase **bearer token** | the JSON API (scripts, the native iOS and Android apps) | Supabase; the phone apps get theirs from `/api/auth/token`, once a person signs in to sync |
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
    B->>F: GET /api/views/envelopes (cookies)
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

The iOS and Android apps work without an account; signing in is what turns on sync. They run outside the browser, so the cookies and the origin check do not fit them. `POST /api/auth/token` takes the same email and password through the same flow and rate limit as `/api/auth/sign-in` (`flows.password_sign_in`) and answers the Supabase session itself, setting no cookie. The app keeps it in the phone's secure storage (Keychain, Android Keystore), sends `Authorization: Bearer <access_token>`, and renews it with `POST /api/auth/token/refresh` (`flows.refresh_sign_in`), keeping the rotated refresh token; a spent one answers 401 `code: session-ended`. Turning sync off ends the session at Supabase too (`POST /api/auth/token/sign-out`), as signing out of the website does: only that device's, and an access token already handed out still runs to its hour. Signing up works the same way: `POST /api/auth/token/sign-up` runs the same sign-up and answers the new session, or, where sign-up is open, `check_email`; `/api/auth/token/sign-up/confirm` then gives the session. None of these routes reads a cookie, so none needs the app's header. What needs the cookie session stays out of the native apps' reach.

**Two-step sign-in** (2026-12-30, optional; `backend/finode/auth/two_step.py`, `locks.py`) is Supabase's own, with an authenticator app. After the password Supabase gives a session of level `aal1`; the code turns it into `aal2`. finode keeps who has it on in its own table `locks` (one row per person, brought up to date from what Supabase says at each sign-in), and `require_authenticated_user` refuses an `aal1` session of anyone with a row, whichever way it was made: Supabase itself would let it in. So a stolen password alone opens nothing, also not when it is used at Supabase directly. Assistants connected by signing in go by their own grants and stay as they are. Each process remembers "no lock" for a minute, so another device's older session may last that much longer after it is turned on. Turning it on, off and changing a forgotten password each take a code. There are no recovery codes (Supabase does not offer them to projects yet): whoever loses their authenticator is let in by the person who runs the server ([data-and-ops.md](../developer/reference/data-and-ops.md), "Passwords").

Sign-up is closed, by invite or open. **Open** (`FINODE_OPEN_SIGNUP`, `backend/finode/auth/open_signup.py`): Supabase makes an account nobody can sign in to and emails a code; entering it confirms the address, sets the password typed with it (whoever typed the address first may not be its owner, and Supabase would keep their password) and signs in. finode refuses to start one while Supabase would let people in unconfirmed. **By invite** (`backend/finode/auth/signup.py`): the invite code is compared in constant time and users are created through Supabase's admin API with the **service key**, which works while Supabase's own sign-up is switched off. They are made unconfirmed and emailed a code, as in open sign-up; an address that already has an account gets the same answer. Only `FINODE_SIGNUP_CONFIRM_EMAIL=false` makes them confirmed at once. That key must stay server-side: never render it, log it or send it to a browser. Password reset (`backend/finode/auth/reset.py`, `/api/auth/forgot`, `/api/auth/reset`) is off unless `FINODE_PASSWORD_RESET=true`. Sign-in and sign-up attempts are slowed per address by the in-memory limiter in `backend/finode/ratelimit.py`.

## The MCP server

`backend/finode/mcp_server/` serves an MCP server at `/mcp` (Streamable HTTP) built on the official `mcp` SDK. It is **stateless with JSON responses**, so any worker can answer any request. It is a plain ASGI route added in `backend/finode/main.py`; `lifespan` starts the SDK's session managers.

| Module | Job |
|---|---|
| `transport.py` | `MCPEndpoint`: check the bearer token, rate-limit it, pick the server for its scope, serve the protected-resource metadata |
| `context.py` | `services()`: build the services for the token's user, the way `dependencies.py` does for an API request |
| `tools.py` | the tools, the instructions text, the prompt |
| `accounts.py` | `AccountIndex.find`: turn `Assets:Cash:HDFC`, or a unique end like `HDFC`, into an account and explain ambiguous or unknown names |
| `categories.py` | the same for categories |

### Tools

Three lists in `tools.py`. Every connection sees all of them; what it may not use only refuses.

| Tools | What they do |
|---|---|
| **Read** (`READ_TOOLS`) | |
| `get_status` | access level, currency, today, size and last change of the books, room left today |
| `get_overview`, `get_net_worth` | the balances, this month and the envelopes at a glance; net worth, every account at what was paid |
| `list_accounts`, `get_account` | accounts with their ids, paths, root, `account_kind` (Cash, Credit, Reserve or Loan) and details, in the person's order of the types |
| `list_categories`, `list_category_icons` | the Income and Expense categories, and the icons one may have |
| `search_transactions`, `get_transaction` | entries by text, dates, account, category, payee, kind, tag or source; pages with `offset` and answers `count`, `spent`, `earned`, `transferred` (and `account_net_change`) over every match |
| `spending_breakdown` | a period by category |
| `list_tags` | the tags in use with their counts |
| `payee_defaults` | how the user usually books a payee: the newest simple entry's accounts, its kind, the use count and other routes (`TransactionService.payee_routes`) |
| `check_balance` | a statement's balance against the books on the same day: whether they agree, the difference and the recent entries, marking those exactly as large as the difference |
| `get_card_bill` | a card's bill from its statement and due days |
| `get_envelopes`, `get_envelope` | the envelopes, Unallocated and Credit Dues; one envelope's register |
| `check_books` | the trial balance, and whether the envelopes agree with the accounts |
| **Write** (`WRITE_TOOLS`) | |
| `record_transaction`, `record_split`, `record_transactions` | one entry; one with several rows; up to 50 entries as one (`TransactionService.record_batch` checks every entry first and names each one at fault, then saves all or none; entries already recorded under their source and reference are skipped, so a batch can be sent again) |
| `update_transaction`, `delete_transaction` | change or delete an entry (deleting is marked destructive) |
| `create_account`, `create_category`, `create_envelope` | add one |
| `fill_envelope`, `move_envelope_money`, `set_envelope_split` | put money in, move it, say which envelopes paid for an entry |
| **Manage** (`MANAGE_TOOLS`) | |
| `update_account`, `close_account`, `reopen_account`, `merge_accounts` | rename, note and card bill days; close; reopen; fold one into another |
| `update_category`, `close_category`, `reopen_category`, `merge_categories` | the same for categories (name and icon) |
| `update_envelope`, `merge_envelopes` | rename or note; fold one into another |
| `rename_tag`, `merge_tags`, `delete_tag` | renaming into an existing tag is a merge; deleting takes the tag off its entries and keeps them |

What holds for all of them:

- **Names and ids.** A tool that takes an account takes its path, a unique end of it, or its id; the tools that move money also take a category there (`Expenses:Groceries`, `Groceries`), and a name that fits several is refused until given in full. An id survives a rename, a path does not.
- **What an entry carries.** `tags` (`update_transaction` also takes `add_tags` and `remove_tags`; a `#word` in a note gets a `notice` instead of being read), `related_to` (an earlier entry's id), `source`, `external_id` and `source_url` (recording the same source and reference again returns the existing entry with `already_recorded: true`; the same reference with different content is an error) and its `envelopes`.
- **`dry_run`.** The five tools that record, change or delete transactions and the three that merge take it. It shares its checks with the real call (`_check_new`, `_check_update`), saves nothing, and works at every access level.
- They call the same services as the API, so every rule and limit applies. Amounts go out as strings, and a service error becomes a `ToolError` with the service's message. No level deletes an account, a category or an envelope, except by merging it away.

**Merging accounts** (`AccountService.merge`, `POST /api/accounts/{account_id}/merge`): the source is folded into an open account of the same type. Its postings move (each entry records who did it in `updated_via`), and the source is deleted for good, in one database transaction. It is refused when an entry has both accounts on opposite sides, and for the types' parents, roots, Opening Balances and contacts' accounts.

One prompt, `monthly_review`. `INSTRUCTIONS` in `tools.py` must be kept in step with the ledger rules.

There are **three access levels** (`TokenScope`: `read`, `write`, `manage`; `manage` is write plus changing accounts, categories, envelopes and tags, migration `d3f5b7c9e1a2`, and nobody has it until they choose it). Each level gets its own server (`SERVERS`, `build_server(access)`) with instructions that say what it may do. A tool a connection may not use is still listed but only refuses, telling the assistant which level the user must allow under Settings › AI assistants: the write tools refuse on a **read-only** connection (except `dry_run=true`), `MANAGE_TOOLS` refuse on anything below `manage`.

### Origin

Transactions record who made them (`created_via` / `updated_via`: `web` for the app, `api` for a request with its own bearer token, `import`, `mcp:<token name>`; `recurring` on entries from before 2026-12-22, when finode kept recurring transactions). The API sends it (`added_by`, `changed_by` on an entry's view); the apps do not show it (2026-12-26).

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

- The access level is stored by finode in `oauth_grants`, because Supabase has no such scopes.
- An ordinary sign-in token has no `client_id` and is **refused on `/mcp`**; conversely an app's token is refused by the JSON API (`auth.reject_app_token`), so it can never act as a full sign-in.
- Disconnecting an app (Settings › AI assistants) revokes the grant and asks Supabase to revoke the app's tokens.
- The consent screen is the app's `/oauth/consent`; a signed-out arrival signs in and comes back to it (`lib/safeNext.ts` keeps `next` inside the app), and the screen sends the browser only to the redirect Supabase checked.

## Isolation

Every query is filtered by the user. `backend/tests/guards/test_isolation.py` proves it: it gives person A a ledger that uses every feature, then person B tries every route, list, form field and assistant token to reach it. A new route cannot ship without being classified there.

Next: [Data and operations](data-and-ops.md).
