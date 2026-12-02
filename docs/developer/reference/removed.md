# Removed on purpose

Features the owner asked to remove. Do not bring any of them back without the owner asking. Dates in headings are when a decision was made. Moved out of CLAUDE.md on 2026-11-07; the rules summary is in `AGENTS.md`.

## No type accounts, no sub-accounts, no groups of categories (2026-11-23, `feature/flat-accounts-categories`)

> **Partly coming back (2026-12-02):** the four types return as parent accounts (root › type › account, nothing deeper), at the owner's request. Sub-accounts a person makes and groups of categories stay removed. Planned, not built: see [the budget boundary](../budget-boundary.md).

At the owner's request ("I don't want the 2-level depth for both accounts and categories"), every account sits straight under Assets or Liabilities with its type as a column, and categories are one flat list. Gone: the four type accounts (`accounts.system_key`, the type's own page and its "Add account", `AccountView.add_url`, `KindRow.group_id`), `MAX_ACCOUNT_DEPTH` and the checks for sub-accounts; `budget_categories.parent_id`, a group's own budget and its minimum (`BudgetService.group_minimum`, `assign_group`, `PUT /api/budget/groups/{category_id}`), the group's screen (`/api/views/budget/groups/{category_id}`, `GroupPage`), the "(other)" row, the "N unused groups hidden" tuck, group hints on Budgets and Categories, subcategories and "Everything else" on a category's page, the form's **Under** picker and the pickers' "＋ New category" group choice (`category_parents`), `CategoryRead.path`, the category register's `own_only`, the report breakdown's `depth` (API and `spending_breakdown`), the assistants' `group` arguments on `create_category`/`update_category`. The one-off conversion command `python -m finode.commands.cash_flow` and the conversion's strict mode went with it (every live book was converted on 2026-11-22). The owner flattened their own categories by hand first; the migration refuses books that still have a subcategory or an untyped account. Details: [ledger.md](ledger.md) ("Flat accounts and categories"), [budget.md](budget.md).

## No net worth, no accounts outside the budget, no investment or loan accounts, no groups of one's own (2026-11-22)

> **Coming back at the owner's request (2026-12-02):** net worth (at what was paid), Investment and Loan accounts outside the budget, and type parent accounts. Groups of one's own stay removed. Planned, not built: see [the budget boundary](../budget-boundary.md). Until each step lands, the rule below still holds.

finode counts cash flow ([ledger.md](ledger.md), "The four account types"). Gone: the Net worth head on Accounts and `net_worth` (report summary, `get_overview`: `cash_on_hand` instead); the budget flag (`on_budget`, `new_accounts_in_budget` on accounts; "Part of the budget" on the forms; the budget dot and key); the Investments and Loans groups; groups a person makes (`POST /api/accounts/groups`, `GroupForm`, `/accounts/new-group`) and sub-accounts; moving an account to another place (it keeps its type); "include in the budget" (`POST /api/budget/accounts/{account_id}/include`) and labelling payments into accounts outside the budget (`POST /api/transactions/{transaction_id}/category`), with the to-do items and the Add screen's category line that used them (`BudgetRead.uncategorised`, `left_out`, `left_out_accounts`, `ignored_accounts`). Do not track worths again without the owner asking.

## No history (2026-11-05, `feature/remove-history`)

finode keeps **no history of what happened to a transaction or an account**, at the owner's request ("I don't want to maintain any kind of history"). The tables `transaction_history`, `account_history` and `account_deletions` are gone (migration `b7d9f1a3c5e2`; its downgrade brings back empty tables), and with them: the Undo button on the toast, the Recently deleted pages (`/transactions/deleted`, `/accounts/deleted`, `/categories/deleted`, the Settings row and their restore routes), the change logs (`/api/transactions/{id}/changes`, `/history`, `/changes`, `/api/accounts/.../changes`, `/api/.../deleted` and `.../restore`) and the assistants' `get_transaction_history`, `get_account_history`, `recent_changes`, `list_deleted_transactions` and `restore_transaction`. **Deleting is for good**: the delete buttons ask first ("This cannot be undone"). What stays is *who*: `transactions.created_via` and `updated_via` (the assistant marker in lists and the details sheet) and the per-row `origin` that merges write. A closed category or account keeps its entries and is reopened with `POST /accounts/{account_id}/reopen` / `/categories/{category_id}/reopen`; there is no list of closed categories any more (a closed account is under "Load more" on Accounts). Do not add a log, snapshot or undo again without the owner asking.

## No Advanced switch (removed 2026-10-24)

`profiles.advanced` and the Advanced page are gone (migration `a9b1c3d5e7f2` drops the column; the downgrade adds it back, off). What it hid is gone or always there: Close account is on an account's menu; Move up/down and the period lock were removed (2026-10-25). Home's "Get started" card stays while steps are left and the Budgets welcome until the first amount is assigned, for everybody. Old backups' `profile.advanced` is read and ignored (`exclude=True`); `ProfileUpdate`/`ProfileRead` no longer carry it.

## No period lock (removed 2026-10-25)

`profiles.locked_through`, `services/lock.py`, the Settings row, the edit page's notice and the budget's closed months are gone (migration `b2d4f6a8c0e3` drops the column; the downgrade adds it back, empty). Nothing refuses an entry for its date. Older backups' `locked_through` is read and ignored.

**Targets and notes were removed (2026-10-24; nobody used them).** The budget has no per-category targets (monthly, weekly, refill, by-date, yearly), no "Assign what is needed" (`/budget/fund`, `BudgetService.fund`), no week-by-week view and no note under a category's name: `budget_targets` is dropped (migration `f2c4e6a8b0d1`, which also has a downgrade that brings back an empty table), the API's `PUT/DELETE /api/budget/categories/{account_id}/target`, the web target page (`/budget/target`, `/budget/note`) and the assistants' `set_budget_target` and `fund_budget_targets` are gone, and older backups' `targets` are read and ignored (`BackupFile.targets` is `exclude=True`). A category's own text (`accounts.details`) stays on its account page. `BudgetRead.underfunded` is gone, and so is the `funding()` rule goals used.

**Goals were removed (2026-11-05, `feature/remove-goals`).** The Save chip (savings goals with money set aside month by month, "Use it for…", the New goal form and sheets) is gone, with the `goals` and `goal_allocations` tables (migration `a6c8e0b2d4f1`; its downgrade brings back empty tables), `BudgetRead.goals` and the three `goal_*` sums, the `/api/budget/goals` routes and the assistants' `create_goal`, `update_goal`, `delete_goal`, `assign_to_goal` and `use_goal`. Budgets has no chips now (the page is the budget alone, `/budget?month=`; there is no `tab`), the identity is `ready_to_assign = money_in_accounts − reserved_for_cards − available − assigned_to_later_months`, and a backup file that still has `goals` restores without them (the field is no longer read). Do not add savings to the budget again without the owner asking.

## The server-rendered pages (removed 2026-11-17)

The Jinja2/htmx pages (`backend/finode/templates`, `backend/finode/static`, `backend/finode/routers/web`, the flash messages, the web sign-in and
`templating.py`) were removed when the finode app took `finode.bijesh.me`, at the owner's request ("I want
the old web UI gone! No dead code"). Every screen they had is in the app (`docs/developer/reference/ui-pages.md`); the
JSON API was already complete, so nothing the books can do went with them. What the API and the assistants needed from
the templating layer lives in `backend/finode/formatting.py` (`money`, `grouping_for`, `group_digits`). The app and the API now
share one address (see "Docker" in `data-and-ops.md`): CORS, `FINODE_FRONTEND_ORIGIN`, `WEB_DOMAIN`, `VITE_API_URL` and
`app.<domain>` went too. Their tests were ported to the API, the views or the app's browser tests, or removed with a
reason; that record is the step-10 triage of the React frontend plan.
