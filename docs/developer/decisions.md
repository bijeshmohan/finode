# Why it is built this way

The decisions that look odd until you know the reason. Each entry says what was decided, why, and what it costs. Where the reason is inferred from the code and its history rather than written down by the owner at the time, it says so with *(inferred)*.

## Balances and the budget are derived, never stored

**Decision.** No balance, no envelope balance, no "Unallocated" is a column. They are computed from postings and the fills and moves (the monthly plan and its "Ready to assign" until 2026-12-19). Since 2026-12-22 the envelopes' own moves are stored beside the books ("The budget is a ledger too" below); the balances still are not.
**Why.** Editing, deleting or restoring a transaction can never leave a stored number stale or wrong. There is one source of truth, and `trial_balance` can re-check it.
**Cost.** Pages must compute from many postings. This is why queries are bulk (one query for all postings, not one per account) and why `backend/tests/guards/test_query_counts.py` exists.

## One currency per person

**Decision.** `profiles.currency` labels every amount. There are no conversions, prices, shares or coins; the `commodities` and `prices` tables were dropped.
**Why (inferred).** The goal is a small, correct, fast core. Multi-currency and own assets multiply the bookkeeping rules (what is a balanced transaction across currencies?) for little benefit to the intended users.
**Cost.** Changing the currency relabels, it does not convert. The migration that did this cannot be undone; restore a backup instead. Importing a file in another currency is refused with a pointer to Settings.

## Accounts go two levels deep, for everybody

**Superseded (2026-11-23, "Flat accounts and categories" and 2026-12-02, "Accounts and the budget boundary" below):** an account sits under its type and nothing deeper; a category is one level under its root. Kept as history.

**Decision.** `Expenses › Food › Groceries` is the deepest there is (`MAX_ACCOUNT_DEPTH = 2`). It is not a setting.
**Why (inferred).** Deep trees make every list, picker and budget screen harder to read, especially on a phone. Templates and the budget only ever nest a group once, which keeps the UI simple. (An earlier version had a per-person depth limit; it was removed.)
**Cost.** People who want finer detail use notes or more categories.

## Categories are labels, not accounts (2026-10-31)

**Superseded (2026-12-19, "Categories and envelopes are two unrelated things" below):** a category is an account again, one level under Expenses or Income. Kept as history.

**Decision.** The books are pure: an expense debits the root `Expenses` account and an income credits `Income`; the line carries a budget category (`postings.category_id`). Nothing is made under Expenses or Income, and there is no "books accounts" feature. This replaced "a category is an Expenses or Income account" (and the interim pairing of each category with an account of the same id).
**Why.** The pairing left ghost accounts (`Expenses:EMI:Loans`) with a zero balance next to transactions, and two trees to keep in step. The budget layer already stood on its own; the books only need one place for spending to land. Category ids equal the old account ids, so links, API clients and exports keep working, and the journal export still writes `Expenses:Food:Groceries`.

## Postings have positive amounts and a side

**Decision.** `amount > 0` and `side` is `DEBIT` or `CREDIT`, enforced by database `CHECK`s.
**Why.** There is no ambiguity about direction, no negative-amount tricks, and the database itself refuses garbage even if a bug slipped past the service.

## The transaction service is the only writer

**Decision.** The apps, the JSON API and assistants all create transactions through `TransactionService`.
**Why.** Balancing, ownership of accounts, closed accounts and limits then exist once. The exceptions (imports and restores fill an empty ledger through repositories) are documented and tested.

## No history

**Decision.** finode keeps no history of what happened to a transaction or an account (2026-11-05). There are no history tables, no Undo, no Recently deleted pages and no change logs; deleting is for good and asks first.
**Why.** The owner does not want to maintain any kind of history. What stays is *who* made or last changed an entry (`created_via`, `updated_via`), so that what an assistant did can be told apart (the apps have not shown it since 2026-12-26).

## The budget sits on top of the ledger

**Decision.** The ledger knows nothing about budgeting. Which accounts count is their type. (Since 2026-12-22 the budget stores its own moves, written with the entries they come from: "The budget is a ledger too" below.)
**Why.** The ledger stays correct and simple whatever the budget does, and the budget can never corrupt it.
**Cost.** The Budget counts only what budget money paid, while the reports (Categories, breakdown, overview) count every line posted to Expenses. They differ where that is the point: an EMI leaves the budget but is a transfer in the reports, and interest the lender charges to a loan is an expense in the reports but touches no budget account, so no envelope sees it.

## The session remembers repeated reads

**Decision.** `repositories/cache.py` keeps the account list, postings and profile for the length of one session, and forgets on every write.
**Why.** Services are written independently, so one page asked for the same accounts and postings four times; at 15 ms a query that was most of the page's time. Remembering is safe because every write path passes through the session (flush, commit, rollback, any non-SELECT), and the memory is not used while the session holds unwritten changes.
**Cost.** Cached lists are shared objects (copy before sorting), and the test suite has to forget between requests to imitate one session per request.

## An overspent category starts the next month at zero

**Superseded (2026-12-17, "Classic envelopes" below):** an overspent envelope now stays short, carrying its negative, until money is moved in; there is no monthly reset. Kept as history.

**Decision.** The deficit is taken out of Ready to assign from then on (the YNAB way), instead of the category carrying a negative.
**Why.** The money was spent from real cash, so the shortfall must come out of what is unassigned. A negative carry would hide it.

## Budgeting starts with the first month anything was assigned

**Superseded (2026-12-22, "The budget is a ledger too" below):** every entry that crossed the budget's edge has its move, from the first one on. Kept as history.

**Why.** Cash is the balance *now*; past spending already left it. Counting earlier spending as overspending would deduct it twice.

## Entries dated in the future are not history

**Decision.** The Transactions page shows only entries up to today. Future entries sit in one collapsed "upcoming" card, on the Transactions page and on account pages.
**Why.** People enter EMI schedules and bills ahead of time; mixing them into the recent list buried what actually happened. Balances also count only up to today, so the list and the numbers agree.

## Server-rendered HTML with htmx, no JavaScript build (superseded 2026-11-17)

*Replaced by "One UI, the app, on the same address as the API" below; kept as the record of why the first UI was built this way.*

**Decision.** Jinja2 templates, vendored htmx, one `app.js`.
**Why (inferred).** One developer, a small app, and no build pipeline to maintain. Pages work without scripts where they can. (This is the documented intent; the project guidance says not to add a build step.)

## A complete JSON API next to the web app and MCP

**Changed since (2026-11-17):** the app itself uses only the API, so nothing is left out any more, sign-in and the destructive account actions included.

**Decision.** The JSON API was once cut down to a small core; on 2026-10-25 the owner decided to keep it for good and asked for it to cover everything the application does (reopening, registers, restoring deleted things, history, related entries, moving and copying budget money, groups, goals, reports). It left out only sign-in, token management and the two destructive account actions; see [The JSON API](api.md).
**Why.** It will be useful in future (scripts, other clients). The cost is more routes to secure, so each is covered by the isolation audit and a parity test, and the web app and assistants still call the services directly.

## Supabase for identity, finode for data

**Decision.** Passwords, sessions and the OAuth server belong to Supabase; the ledger is in the same Postgres. App tokens and OAuth grants are finode's own tables.
**Why (inferred).** Authentication is hard to get right and not what this project is for. Supabase gives sign-in, token refresh and an OAuth 2.1 server for AI connectors.
**Cost.** finode depends on Supabase being up for sign-in. Read/write scope for connectors is stored by finode because Supabase has no such scope.

## Stateless MCP with JSON responses

**Decision.** Any worker can answer any `/mcp` request.
**Why (inferred).** With two or more workers behind a proxy, session affinity would be a failure mode. Tools are plain calls into the services, so they do not need a session.

## Tokens and app tokens are walled off from each other

**Decision.** A personal access token or an OAuth app token only works on `/mcp`; a normal sign-in token is refused there; an app's token is refused by the JSON API and web UI.
**Why.** Connecting an assistant must never hand it the ability to act as a full sign-in (changing the password, minting tokens, deleting the account).

## No Advanced switch (removed 2026-10-24)

**Decision.** There was a switch (`profiles.advanced`) that hid rarely used features. It is gone: the features it hid (budget targets, since removed too, move up/down, the period lock) are removed; closing accounts is always available in the place they belong.
**Why.** With targets gone only two small features were left behind a whole page and a setting. A rarely used feature should live in a menu or a row, not behind a switch.

## Typed columns for settings

**Decision.** A setting is a column on `profiles`, not a JSON blob or Supabase `user_metadata`.
**Why.** A column has a type, a default and a migration. `user_metadata` is writable by users directly and is copied into every token.

## One backup file format, restore only into an empty ledger

**Decision.** The JSON backup restores only into an empty ledger, all or nothing, with new ids.
**Why.** Merging two ledgers safely is a hard problem with little payoff. An empty target means the restore either fully works or changes nothing.

## Amounts use the Indian lakh and crore grouping for INR only

**Decision.** `12,34,567.00` for rupees; thousands grouping for every other currency, even where lakh-style is also used (PKR, BDT), unless asked.
**Why (inferred).** The first users are Indian. Doing it for one currency was cheap and safe; extending it is one line per currency.

## Feature freeze and the MVP scope

**History:** the scope has moved a good deal since (envelopes instead of monthly budgets, sharing with contacts, the phone apps); what was taken out again is in [removed.md](reference/removed.md).

The owner froze new features on 2026-10-14 and defined the MVP on 2026-10-18: correct double entry, monthly budgets (future-proofed for weekly and yearly), a minimal web UI, an MCP server, removing unused code, speed, and documentation. Splitting expenses with friends is a good idea explicitly *not* in the MVP. A review of what to keep or cut is planned for about 2026-11-04.

## A reference on the entry, not an idempotency-key table

**Decision.** Retrying a write safely is done with `source` + `external_id` on the transaction (unique per person), not with a separate table of request keys. Recording the same pair with the same date and rows returns the entry already there; with different content it is an error.
**Why.** The reference is also what an assistant needs later to reconcile or find an entry ("the bank message this came from"), so one field serves both. A key table would need expiry and would still not say where an entry came from. (Asked for by the owner as part of making finode friendly to AI assistants, 2026-10-25; the plan itself is no longer kept.)
**Cost.** A write without a reference is not protected from being repeated. The assistants' instructions tell them to pass one for anything that comes from outside.

## Budget categories are their own table, a label on each line

**Superseded (2026-12-19, "Categories and envelopes are two unrelated things" below).** Kept as history.

**Decision.** The budget plans against `budget_categories` (spending or earning, two levels), not against Expenses accounts. A category is a label on each line of a transaction (`postings.category_id`), so one entry can be split over several categories and a payment into a loan can carry "EMI" without any expense account being made up for it. (Changed in part by "Categories are labels, not accounts" above: an account no longer stands for a category; the line carries it.)
**Why.** The old design made "ghost" accounts such as `Expenses:EMI:Loans` just to hang a plan on, repeated the loan-payment rule in five places, and mixed what money was for with what the books record. The owner asked for a budgeting layer on top of the books (2026-10-28), flexible for a person who only wants to budget an EMI and for one who wants interest as a real expense.
**Cost.** The books lose the per-account expense view (the journal export recreates it from the labels). A line names an account, or only its category (`PostingCreate`); a category's id is not accepted where an account goes (it was for a day, and removed).

## One UI, the app, on the same address as the API

**Decision.** The React app (`frontend/`) is finode's only UI in a browser and answers on the API's own address: Traefik sends the API's paths (`/api`, `/mcp`, `/.well-known`, the API docs) to the API's container and every other path to the app's (2026-11-17). The server-rendered Jinja/htmx pages were removed outright, not kept beside it.
**Why.** The owner asked for the app at `finode.bijesh.me` and the old pages gone ("No dead code"). One address keeps the session cookies host-only and `SameSite=Lax` with no CORS at all: a change is accepted only from the address the request came in on, with `X-Finode: 1`. Keeping two UIs would have meant every rule about how a screen reads living twice; the views (`/api/views/…`) already hold it once.
**Cost.** The app needs a build step (Node) and the server now serves no page of its own, so the API's health check and every API path outside `/api` must be named in `compose.yaml`, the service worker and the browser tests' server (`backend/tests/guards/test_compose_routes.py`). When the app and the API move to separate machines, one proxy in front of both keeps this single address; two addresses would bring back CORS and a cross-site cookie decision.

## Two halves side by side: `backend/` and `frontend/`

**Decision.** The repository holds the API in `backend/` (the `finode` package, migrations, tests, its own `pyproject.toml`, `uv.lock` and `Dockerfile`) next to the app in `frontend/` (its own `package.json` and `Dockerfile`). `compose.yaml`, the one `.env`, the `Makefile` and the docs stay at the root (2026-11-17). The package is `finode`, not `app`; sign-in lives in `finode/auth/`. The API's tests are grouped by area, and the guards on the app's CSS and icons are Vitest tests in `frontend/`.
**Why.** After the move to React the API sat at the root while the app sat in a folder, and the Python package had a generic name. With two equal halves each tool runs from its own folder with its own lock file and image, CI and Dependabot point at one folder each, and a test lives with the code it checks. The owner asked for a layout an experienced full-stack developer would expect, with no debt left behind.
**Cost.** Python commands run in `backend/` (or through `make` from the root). The deploy command is unchanged (`docker compose up -d --build` at the root), as are the database and its migration history; the API image is built from `backend/`, and the app's from the root since it reads `shared/` (2026-12-26).

## Cash flow, not net worth: four account types, all in the budget

**Superseded (2026-12-02, "Accounts and the budget boundary" below).** Kept as history.

**Decision.** Every account a person adds is a Bank Account, Cash, a Credit Card or a Prepaid Wallet, and is part of the budget because of its type (2026-11-22). There are no accounts outside the budget, no groups of one's own, no investment or loan accounts and no net worth. A SIP, an EMI or a deposit is spending in a category; money borrowed into the bank is income under Borrowed, an investment sold income under Redeemed; a card purchase is spent when swiped. Each person orders the four types. Books from before were converted once (`services/data/cash_flow.py`, the command `python -m finode.commands.cash_flow`), and older backups are converted as they are restored.
**Why.** The owner wants to see money in and out, not what things are worth, and nobody should have to decide whether an account is in the budget. The budget already counted cash flow; what changed is what can be added and what is shown.
**Cost.** Worths (a fund's value, what is left on a loan) are not tracked at all. An account keeps its type for good (merge or close it to change). The conversion deleted entries that only kept a worth (opening balances of loans, value updates); a backup taken before still has them.

## Flat accounts and categories, and no guessed types

**Partly superseded (2026-12-02, "Accounts and the budget boundary" below):** each type is a parent account again. That no type is guessed, and that categories are one flat list, still holds.

**Decision.** Every account sits straight under Assets or Liabilities with its type as a column, and categories are one flat list (2026-11-23). The person gives every account its type; finode never picks one: an untyped account in an import, a restore or the migration is refused and named, to be fixed by hand.
**Why.** The owner is simplifying finode: the depth carried a group's own budget and screen, the "(other)" row, sub-accounts, type pages and their rules, for little use once every account is one of four types. A guessed type silently put money in the wrong place.
**Cost.** Subcategories are gone for good (the owner flattened their own before the change; older files are flattened on the way in, a clashing name taking its group's name). The ledger export's paths lose the type (`Assets:HDFC`), so it carries a `; kind:` label instead, and an import of an account with neither the label nor the older `Assets:Bank Account:HDFC` path is refused rather than given a type.

## Accounts and the budget boundary (2026-12-02)

**Decision.** finode grows from cash flow to a person's whole finances without making the budget harder. Four account types (Cash, Credit, Reserve, Loan), each a parent account; the type decides the budget (Cash and Credit inside, Reserve and Loan outside) and never changes; everything that crosses the boundary carries a category; contact accounts sit inside the budget under `Contacts`; net worth counts every account at what was paid. It replaces "Cash flow, not net worth" and, for accounts, "Flat accounts and categories" above. Step 2 (Cash and Credit as parent accounts, Bank Account and Prepaid Wallet folded into Cash), step 3 (Reserve and Loan outside the budget, a category on every crossing), step 4 (a contact's accounts under `Contacts`, inside the budget; settling up a transfer; forgiving a debt spending or earning under a category) and step 5 (net worth at what was paid, the Accounts page's figure) are built. Their keys are singular (`assets.investment`, `liabilities.loan`) so they never meet the plural keys of the old built-in groups, which an old backup's restore still retires into categories. Since 2026-12-19 crossing needs no category ("Categories and envelopes are two unrelated things" below). Detail: [how the budget works](reference/budget.md#how-the-budget-works).
**Why.** The owner wants net worth, investments and loans ("power to the user") with less choice for the person: the type alone places an account, so no account ever moves across the boundary and past budgets never change because of one. A per-account, changeable in-budget choice was tried in discussion and dropped for that reason. YNAB settles the same question the same way (types fixed at creation, budget and tracking accounts).
**Cost.** One level more in the account tree and new paths (`Assets:Cash:HDFC`) for the API and assistants; Bank Account, Cash and Prepaid Wallet fold into one type; moving contacts inside the budget moves spending a friend paid from the month it was paid back to the month of the bill; investments stay at cost.

## Classic envelopes (2026-12-17)

**Decision.** The budget is envelopes whose balances carry forward: money is put in from Unallocated on a day, moved between them and spent, with no monthly plan and no reset. A short envelope stays short until it is covered, and a card is spent from like cash. The monthly plan became fills on the 1st of each month.
**Why.** The owner anchored the budget on classic envelope budgeting: an envelope should feel like an account, with a balance and a register, not like a column in a month.
**Cost.** The budget no longer says what a month was planned to be, only what was put in and spent. Its screens, routes and tools for a month went ([removed.md](reference/removed.md)).

## Categories and envelopes are two unrelated things (2026-12-19)

**Decision.** A category is an account one level under Expenses or Income and says what money was for; an envelope is a part of the budget and says what paid. An entry may name several of each, with amounts, and neither is worked out from the other. It undoes "Categories are labels, not accounts" (2026-10-31) and "envelopes replace spending categories" (2026-12-17).
**Why.** The owner's words: "Categories and Envelopes are 2 unrelated concepts, don't try to mix them!" A SIP has an envelope and no category, loan interest a category and no envelope. One thing doing both jobs needed a category on every transfer that left the budget.
**Cost.** Two things to say about an entry instead of one, so both are optional and what is left waits under To sort. The API still writes a category as the root plus `category_id`, the shape the apps read.

## A ledger is kept in a book (2026-12-22)

**Decision.** The ledger is four tables: `books`, `accounts`, `transactions`, `postings`. Everyone has one book for now, and `book_id` stands on all three of the others, postings included.
**Why.** The owner wants books as the container of the ledger. A posting could find its book through its entry, but carrying it lets the database itself refuse a line whose entry and account are in different books, which no service check can promise.
**Cost.** One more column on every row and two more keys checked on every line. Several books per person stay out until every read is filtered by book, which `uq_books_user` guards.

## The budget is a ledger too (2026-12-22)

**Decision.** The budget is kept like the books, in the same `books`: `envelopes` for accounts, `moves` for transactions, `legs` for postings (single-word names, the owner's choice). Every book starts with three envelopes of finode's own: Unallocated, and Inflow and Outflow, which are never shown. Legs are signed and add up to zero; an entry that crosses the budget's edge has one move, dated as it is.
**Why.** Unallocated was the one envelope without a row, worked out as what was left over, and a fill and a spend were stored in two shapes. Now every change reads the same way, Unallocated has a history like any envelope, and the budget can be checked against the books instead of being defined by them. "Entries" and "lines" were not used because the code already says them for the books.
**Cost.** What used to be derived is stored, so it could drift: one place writes both ledgers (`TransactionRepository`), and every test ends with a check that they agree. Saving an entry reads finode's envelopes (one more round trip) and writes two more inserts; envelope figures are read from the legs alone, without the postings.

## A shared bill is one you paid (2026-12-22)

**Decision.** Splitting a bill says only who shares it and how. The person always paid it, from one or more of their own accounts, and those accounts, their share's categories and its envelopes are the entry's own lines. The `payments` table and `splits.category_id` went.
**Why.** The owner's question: "I'm only concerned about what I have paid, right?" A friend records what they paid in their own books. Who paid was stored twice (in `payments` and on the entry), and it made the Split form ask for an account, a category and other people's payments.
**Cost.** A bill a friend paid leaves no trace until it is paid back, so what is owed to them is not shown. Older bills a friend paid part of can be read and reversed, not edited.

## Native phone apps with no shared code (2026-12-07)

**Decision.** The iPhone app is Swift and SwiftUI, the Android app Kotlin and Compose. They share data (`shared/`), never code, and use only the JSON API.
**Why.** The owner wants each to be a model of its platform's own look and behaviour (Liquid Glass, Material 3 Expressive), which a shared UI gets in the way of.
**Cost.** Every rule a phone works out itself exists three times: on the server, in Swift and in Kotlin. The worked examples (`shared/examples/worked/`) hold the three to the same answers.

## The phones keep the books themselves (2026-12-23)

**Decision.** Each phone app holds the whole books in its own database, answers every page from it and saves every change there first. The server and the phone then exchange changes through a feed. Since 2026-12-27 an account is needed only to sync: the apps open into books kept only on the phone.
**Why.** An app that waits for a server feels slow and stops working without a connection. The owner wants recording an entry never to fail because the server can't be reached.
**Cost.** A change feed with triggers on every synced table, receipts so a change sent twice is saved once, and page rules written again on each phone. Detail: [sync](reference/sync.md).

## The latest change wins (2026-12-28)

**Decision.** When an entry was changed in two places, the later change stands and nobody is asked, except about money that would be lost.
**Why.** The owner's rule: syncing goes unnoticed. A question about versions means nothing to someone who only wants their entry right.
**Cost.** The older of two edits is gone for good.

## OpenTelemetry for watching the server (2026-12-26)

**Decision.** Logs, traces and metrics leave the server through OpenTelemetry and a collector of its own, to whichever service the person running finode chooses (Grafana Cloud's free plan is what the docs describe). It is off until it is set up.
**Why.** It is the industry's standard, so the service behind it can change without touching the code.
**Cost.** One more container when it is on, and tests that hold what may never be in what is sent: nothing a person typed, and not who asked. Detail: [observability](reference/observability.md).
