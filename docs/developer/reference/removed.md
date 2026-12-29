# Removed on purpose

Features the owner asked to remove. Do not bring any of them back without the owner asking. Dates in headings are when a decision was made. Moved out of CLAUDE.md on 2026-11-07; the rules summary is in `AGENTS.md`.

## Pinned accounts (2026-12-27, for the first release)

At the owner's request ("As part of our MVP, let's drop our accounts pinning feature"). Gone from the web, iOS and
Android: Pin to top / Unpin in an account's "…" menu and the Pinned list at the top of Accounts. Gone from the server:
the column `accounts.pinned` (migration `d2f4a6c8e0b1`; a downgrade brings it back with nothing pinned), `pinned` on
`PATCH /api/accounts/{account_id}`, on the account answers and the assistants' `update_account` and `list_accounts`, and
`pinned` and `can_pin` on the account views. A backup that still carries pins restores without them.

What stays, for a while: `GET /api/sync` sends `pinned: false` with every account (`STILL_SENT` in
`services/sync/sync.py`), because the iPhone app from before cannot read an account without it.

## Source, Added and Changed on an entry's page (2026-12-26, put off for the first release)

At the owner's request ("I don't think the bottom 3 rows are needed to be displayed for MVP"). Gone from the web, iOS and
Android: the slip's last three rows, where an entry came from (`source`, with its link and reference on the web) and which
assistant added or changed it. What stays: the columns (`source`, `external_id`, `source_url`, `created_via`,
`updated_via`), the duplicate check on a source's reference, the backup, and the fields on `/api/views/transactions/{id}`
and the phones' own details, so the rows can come back without a migration.

## Home (2026-12-23, put off for the first release)

At the owner's request. The app opens on **Envelopes**, and the tabs are Envelopes, Accounts, Categories, Tags. Gone:
the Home screen on every app (`features/home` on the web, `HomeScreen` and `HomeTiles` on iOS and Android): the
greeting, Left to spend with the pace chart, Next 7 days, Where it went, the net worth row, Get started and Recent.
`/` leads to `/envelopes`.

What stays: `GET /api/views/home` and `services/pages/home.py`, whole and tested, because the phones' home screen widgets
read the month's figure from it and Home needs it to come back. What only Home led to has a new way in: Transactions
from **All transactions** on Accounts, Coming up from the to-do bell, Contacts from Settings. Since 2026-12-27 the phones
have Transactions in the bar, and Contacts and Tags in the side panel (`ui-look.md`, "The phones' bar and side panel").

**If it comes back:** the screens as they were are in the git history before this change; the design is in the project
files (`home-screen/`, the blend of directions A and B).

## Bills a friend paid (2026-12-22)

At the owner's request ("Drop it, only bills I paid"): a shared bill is one you paid, from one or more of your accounts.
Gone: the tables `payments` and the column `splits.category_id` (migration `e3a5c7d9f1b4`; a downgrade works both out
again from the entries), "Someone else paid some of it" on every app, `self_paid` and `paid` on a bill's `share`, and debts
between friends passing through your books. A friend's bill is recorded when you pay them back, as an ordinary expense.
Bills recorded before keep their entries and what is owed. A shared income still says who received some of it for you.

## Linking with people who use finode (2026-12-22, put off for the first release)

At the owner's request, to keep Contacts small: it helps only once friends use finode too. Gone: the tables
`contact_invites`, `contact_links`, `contact_blocks` and `contact_proposals` (migration `c8e1a3b5d7f0`, which deletes
them for good: a downgrade makes them again, empty), `services/contact_link.py` and `contact_proposal.py`,
`/api/invites/…`, `/api/proposals/…`, `/api/views/proposal-form`, a contact's `link`, `invite`, `unlink`, `unblock` and
`proposals` routes, `link`, `waiting` and `send` on the contacts' views, `FINODE_MAX_INVITES_PER_DAY`,
`FINODE_INVITE_DAYS` and `FINODE_MAX_PROPOSALS_PER_DAY`, and on every app Invite to finode, Unlink, Shared with you and
Send to X.

What stays: contacts, splits, loans and settling up; and every bill accepted from someone, as an ordinary shared expense.

**If it comes back, keep the rules agreed on 2026-12-02 to 05:** a link is made only by invite and accept, with a
one-time token the owner sends themselves (only its hash kept; finode sends nothing); nobody can look up who is on
finode; a shared bill reaches a linked person only as a proposal they accept into their own books, with their own
category and account; declining is quiet; unlinking and blocking are per contact; invites and proposals are capped per
day. The code as it was is in the git history before this change.

## Recurring transactions (2026-12-22, for the first release)

At the owner's request, to keep the first release small. Gone: the rules (`recurring_transactions`,
`recurring_postings`; migration `a4c6e8f0b2d5`, which deletes them for good: a downgrade makes the tables again, empty),
the background runner and `FINODE_RECURRING_INTERVAL_MINUTES`, `/api/recurring/…`, the views `/api/views/recurring` and
`/api/views/recurring-form`, the Recurring page and form on every app, the Repeat choice on the phones' Add screen, the
rules in Coming up, Next 7 days and the to-do bell, and the assistants' `list_recurring`, `create_recurring`,
`stop_recurring`, `resume_recurring` and `skip_recurring_occurrence`.

What stays: every entry a rule recorded, as an ordinary entry (`created_via` still says `recurring`); **Repeat** on an
entry's page, which starts a new entry from it; and entries dated ahead, which Coming up still lists. A backup from
before restores without its rules and says how many were left out (`recurring_left_out`).

## The monthly budget (2026-12-19, classic envelopes)

At the owner's choice of classic envelopes ([budget.md](budget.md#how-the-budget-works)): the month-by-month plan is gone. Its
rows became envelope fills on the 1st of each month (migration `a8c0e2f4b6d9`, which can be undone) and
`budget_allocations` was dropped. Gone with it: the Budgets page and its Move money page (`/budget` and `/budget/move`), the Assign and Move sheets on the phones, assigning a month's amount
(`PUT /api/budget/categories/{category_id}`), moving assigned money (`POST /api/budget/move`), "Copy last month's
amounts" (`POST /api/budget/copy`), the views `/api/views/budget` and `/api/views/budget-move`, the reset of an
overspent category on the 1st, and the assistants' `get_budget`, `assign_to_category`, `move_budget_money` and
`copy_budget_from_previous_month`. A backup's `allocations` is written empty; an older file's are restored as fills.

## No type accounts, no sub-accounts, no groups of categories (2026-11-23, `feature/flat-accounts-categories`)

> **Partly back (2026-12-02):** the types return as parent accounts (root › type › account, nothing deeper), at the owner's request. Cash and Credit came in step 2 (`accounts.system_key` marks a type's parent again, which nobody can change or post to), Reserve and Loan in step 3 (2026-12-05). Sub-accounts a person makes and groups of categories stay removed. See [budget.md](budget.md#how-the-budget-works) and [ledger.md](ledger.md) ("The account types").

At the owner's request ("I don't want the 2-level depth for both accounts and categories"), every account sits straight under Assets or Liabilities with its type as a column, and categories are one flat list. Gone: the four type accounts (`accounts.system_key`, the type's own page and its "Add account", `AccountView.add_url`, `KindRow.group_id`), `MAX_ACCOUNT_DEPTH` and the checks for sub-accounts; `budget_categories.parent_id`, a group's own budget and its minimum (`BudgetService.group_minimum`, `assign_group`, `PUT /api/budget/groups/{category_id}`), the group's screen (`/api/views/budget/groups/{category_id}`, `GroupPage`), the "(other)" row, the "N unused groups hidden" tuck, group hints on Budgets and Categories, subcategories and "Everything else" on a category's page, the form's **Under** picker and the pickers' "＋ New category" group choice (`category_parents`), `CategoryRead.path`, the category register's `own_only`, the report breakdown's `depth` (API and `spending_breakdown`), the assistants' `group` arguments on `create_category`/`update_category`. The one-off conversion command `python -m finode.commands.cash_flow` and the conversion's strict mode went with it (every live book was converted on 2026-11-22). The owner flattened their own categories by hand first; the migration refuses books that still have a subcategory or an untyped account. Details: [ledger.md](ledger.md) ("Flat accounts and categories"), [budget.md](budget.md).

## No net worth, no accounts outside the budget, no investment or loan accounts, no groups of one's own (2026-11-22)

> **Coming back at the owner's request (2026-12-02):** net worth (at what was paid), Reserve and Loan accounts outside the budget, and type parent accounts. Groups of one's own stay removed. **Back since step 3 (2026-12-05):** Reserve and Loan accounts, outside the budget by their type, at first with a category on the outside line of every entry that crosses the edge (not since 2026-12-19; the budget flag, "include in the budget" and the to-do items stay gone). **Net worth is back since step 5 (2026-12-05):** the Accounts page's figure, at what was paid (`services/ledger/net_worth.py`, `/api/views/accounts`, the assistants' `get_net_worth`; its own route `GET /api/reports/net-worth` went unused on 2026-12-19); `cash_on_hand` stays in the summary and `get_overview`. See [budget.md](budget.md#how-the-budget-works). What follows is the history of the 2026-11-22 removal.

finode counts cash flow ([ledger.md](ledger.md), "The account types"). Gone: the Net worth head on Accounts and `net_worth` (report summary, `get_overview`: `cash_on_hand` instead); the budget flag (`on_budget`, `new_accounts_in_budget` on accounts; "Part of the budget" on the forms; the budget dot and key); the Investments and Loans groups; groups a person makes (`POST /api/accounts/groups`, `GroupForm`, `/accounts/new-group`) and sub-accounts; moving an account to another place (it keeps its type); "include in the budget" (`POST /api/budget/accounts/{account_id}/include`) and labelling payments into accounts outside the budget (`POST /api/transactions/{transaction_id}/category`), with the to-do items and the Add screen's category line that used them (`BudgetRead.uncategorised`, `left_out`, `left_out_accounts`, `ignored_accounts`). Market values and prices stay out: net worth counts what was paid.

## No history (2026-11-05, `feature/remove-history`)

finode keeps **no history of what happened to a transaction or an account**, at the owner's request ("I don't want to maintain any kind of history"). The tables `transaction_history`, `account_history` and `account_deletions` are gone (migration `b7d9f1a3c5e2`; its downgrade brings back empty tables), and with them: the Undo button on the toast, the Recently deleted pages (`/transactions/deleted`, `/accounts/deleted`, `/categories/deleted`, the Settings row and their restore routes), the change logs (`/api/transactions/{id}/changes`, `/history`, `/changes`, `/api/accounts/.../changes`, `/api/.../deleted` and `.../restore`) and the assistants' `get_transaction_history`, `get_account_history`, `recent_changes`, `list_deleted_transactions` and `restore_transaction`. **Deleting is for good**: the delete buttons ask first ("This cannot be undone"). What stays is *who*: `transactions.created_via` and `updated_via` (shown nowhere in the apps since 2026-12-26) and the per-row `origin` that merges write. A closed category or account keeps its entries and is reopened with `POST /accounts/{account_id}/reopen` / `/categories/{category_id}/reopen`; there is no list of closed categories any more (a closed account is under "Load more" on Accounts). Do not add a log, snapshot or undo again without the owner asking.

## No Advanced switch (removed 2026-10-24)

`profiles.advanced` and the Advanced page are gone (migration `a9b1c3d5e7f2` drops the column; the downgrade adds it back, off). What it hid is gone or always there: Close account is on an account's menu; Move up/down and the period lock were removed (2026-10-25). Old backups' `profile.advanced` is read and ignored (`exclude=True`); `ProfileUpdate`/`ProfileRead` no longer carry it.

## No period lock (removed 2026-10-25)

`profiles.locked_through`, `services/lock.py`, the Settings row, the edit page's notice and the budget's closed months are gone (migration `b2d4f6a8c0e3` drops the column; the downgrade adds it back, empty). Nothing refuses an entry for its date. Older backups' `locked_through` is read and ignored.

**A category's note was removed (2026-12-24, the owner: "Only a name, icon & a colour").** Gone from the three apps, `/api/categories`, the category views, the assistants' `create_category` and `update_category`, the backup and the ledger export. An older app, backup or ledger file that still carries one is read and the note passed over (a backup from before version 9 still gives it to the envelope the category becomes). Accounts and envelopes keep theirs. Notes written before are not erased: they stay in `accounts.details` of the category's account, shown nowhere, and no migration was needed.

**Targets and notes were removed (2026-10-24; nobody used them).** The budget has no per-category targets (monthly, weekly, refill, by-date, yearly), no "Assign what is needed" (`/budget/fund`, `BudgetService.fund`), no week-by-week view and no note under a category's name: `budget_targets` is dropped (migration `f2c4e6a8b0d1`, which also has a downgrade that brings back an empty table), the API's `PUT/DELETE /api/budget/categories/{account_id}/target`, the web target page (`/budget/target`, `/budget/note`) and the assistants' `set_budget_target` and `fund_budget_targets` are gone, and older backups' `targets` are read and ignored (`BackupFile.targets` is `exclude=True`). A category's own text stayed then, and went on 2026-12-24 (above). `BudgetRead.underfunded` is gone, and so is the `funding()` rule goals used.

**Goals were removed (2026-11-05, `feature/remove-goals`).** The Save chip (savings goals with money set aside month by month, "Use it for…", the New goal form and sheets) is gone, with the `goals` and `goal_allocations` tables (migration `a6c8e0b2d4f1`; its downgrade brings back empty tables), `BudgetRead.goals` and the three `goal_*` sums, the `/api/budget/goals` routes and the assistants' `create_goal`, `update_goal`, `delete_goal`, `assign_to_goal` and `use_goal`. Budgets has no chips now (the page is the budget alone, `/budget?month=`; there is no `tab`), the identity is `ready_to_assign = money_in_accounts − reserved_for_cards − available − assigned_to_later_months`, and a backup file that still has `goals` restores without them (the field is no longer read). Do not add savings to the budget again without the owner asking.

**The month picker was removed (2026-12-28).** The web's month pill and its sheet, the iPhone's month button and wheel, Android's month chip and grid, and the list of a card's cycles behind its dates all went at the owner's request, once the months became bars ("I believe it won't be necessary once we have our new month bar scroller"; `ui-look.md`, "Months as bars"). `?month=` and `?cycle=` still open a page on one.

## The server-rendered pages (removed 2026-11-17)

The Jinja2/htmx pages (`backend/finode/templates`, `backend/finode/static`, `backend/finode/routers/web`, the flash messages, the web sign-in and
`templating.py`) were removed when the finode app took `finode.bijesh.me`, at the owner's request ("I want
the old web UI gone! No dead code"). Every screen they had is in the app (`docs/developer/reference/ui-pages.md`); the
JSON API was already complete, so nothing the books can do went with them. What the API and the assistants needed from
the templating layer lives in `backend/finode/formatting.py` (`money`, `grouping_for`, `group_digits`). The app and the API now
share one address (see "Docker" in `data-and-ops.md`): CORS, `FINODE_FRONTEND_ORIGIN`, `WEB_DOMAIN`, `VITE_API_URL` and
`app.<domain>` went too. Their tests were ported to the API, the views or the app's browser tests, or removed with a
reason; that record is the step-10 triage of the React frontend plan.
