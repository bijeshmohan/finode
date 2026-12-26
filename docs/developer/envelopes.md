# Classic envelopes (agreed 2026-12-17, being built)

> **Since 2026-12-19 (migration `b9d1f3a5c7e0`):** envelopes are their own table, apart from categories, and each entry that leaves the budget is split across envelopes by amount (categories become accounts next). See [categories-and-envelopes.md](categories-and-envelopes.md). Below, read "spending category" as "envelope" and `category_id` on moves as `envelope_id`; the rest holds.
>
> **Since 2026-12-22 (migration `f3b5d7c9e1a4`):** the budget is a ledger of its own in the person's book: `envelopes`, `moves` and `legs` replace `envelope_moves` and `envelope_spends`, and Unallocated is an envelope finode keeps instead of a figure worked out from the accounts. See [reference/budget.md](reference/budget.md). How envelopes behave is unchanged; the books are still never posted to.
>
> **Since 2026-12-23 (migration `d8f2a6c4e1b3`):** finode's own **Credit Dues** envelope holds what is owed on Credit accounts, by itself. See [reference/budget.md](reference/budget.md).

The owner anchored the budget on classic envelope budgeting (2026-12-16) and approved the look on 2026-12-17
(mock-ups: project files `envelopes/`). This page is the model the build follows; [reference/budget.md](reference/budget.md)
describes what is built today and is updated step by step.

## What an envelope is

- **An envelope is an account outside the ledger.** It holds part of the money that really sits in the budget's
  accounts (Cash and Credit, people's accounts under them included). It has a **balance**, a page with a **register** (every line
  with the balance after it) and dated **fills and moves**. The books never post to it: nothing in `postings` changes.
- **Envelopes replace spending categories** (the owner's choice, 2026-12-17): you spend from an envelope. Every app,
  form, list, assistant tool and message says "envelope" where it said a spending category; the Add screen's later
  filing, the "to categorise" card and Edit pick an envelope. The Categories screen keeps only **income labels**
  (earning categories), which are not envelopes: income raises the money in the budget's accounts and so lands in
  **Unallocated**. Under the hood an envelope is still a `budget_categories` row of kind spending (its id, icon,
  colour and every posting's `category_id` stay), so no entry is rewritten; only the words and screens change.
- **Unallocated** = the budget accounts' balance (as `cash` today: Cash minus what is owed on Credit, people's Cash and Credit
  accounts included) minus the sum of every envelope's balance. It is the money not in any envelope yet. It can go
  below zero (more put into envelopes than there is); the page then shows it in red with **Take back**.

## What moves money

| Line in an envelope's register | Stored as | Effect |
|---|---|---|
| Fill | an envelope move from Unallocated, dated | envelope up, Unallocated down |
| Move to / from another envelope | an envelope move between two envelopes, dated | one down, the other up |
| Take back | an envelope move to Unallocated, dated | envelope down, Unallocated up |
| Spend (or a refund) | nothing new: the entry's line in that category, as `activity` is counted today (`mixed_shares` included) | envelope down (up) |

- New table `envelope_moves`: `id`, `user_id`, `date` (a `Day`), `from_category_id` (null = Unallocated),
  `to_category_id` (null = Unallocated), `amount` (> 0), `note`. Never both null, never the same.
- **A balance carries forward for ever.** There is no monthly reset. An envelope that is spent below zero **stays
  negative until covered** (a move into it); it does not take from Unallocated on the 1st. Card spending is treated the
  same as cash (the owner's simpler choice; YNAB's card rule is not copied).
- A fill or move dated ahead counts from its date, like an entry dated ahead (Coming up lists both).
- **Spending not yet put in an envelope** (Uncategorised) is in none: it lowers Unallocated until it is filed from the "to categorise" card,
  when it moves to its envelope.
- Moving out more than an envelope holds is allowed only when the person confirms (it makes the envelope short).

## Screens (all three apps)

- **Envelopes** (replaces Budgets; the tab is "Envelopes"): since 2026-12-23 no hero: one card with only what needs the person
  (Unallocated with **Fill**, each envelope below zero with **Cover**, entries to sort), gone when nothing does; then every
  other envelope: name (no icon since 2026-12-23), a bar of what is left of the last fill, the balance. No month pill: it is now.
- **One envelope**, one month at a time since 2026-12-25: its name, what was in it at the month's end (today for this
  month), what the month started with, its fills, spending and moves out, **Fill** and **Move** (this month only), then
  that month's register by day with the balance after each line. The money still carries over; nothing resets. Closing a category closes its
  envelope; what is left goes back to Unallocated (a move dated that day).
- **Fill envelopes**: a sheet listing the envelopes with an amount each, "Same as last fill" per envelope and for all;
  one save writes one move per envelope. **Cover** opens the move sheet from Unallocated (or the fullest envelope when nothing is unallocated) with the shortfall typed in.

## Moving from today's budget

- One migration turns every `budget_allocations` row into a fill dated the 1st of its month, then drops the table.
  Budgeting still starts with the first fill: spending before it is not in any envelope.
- Balances change once: today an overspent category is reset on the 1st and the gap taken from Ready to assign; under
  envelopes it stays in the envelope. On the owner's books (2026-12-16) Beauty, Gifts, Subscriptions and Supplies carry
  −1,687.98 together and Unallocated is that much higher.
- Gone: months on the budget (`assigned`, `available` per month, `assigned_to_later_months`, `overspent_last_month`,
  "Copy last month's amounts"), `budget_allocations`. Kept: Coming up, the to-do bell, the "to categorise" card,
  `mixed_shares`, Reserve and Loan outside.
- API: `POST /api/envelopes/moves` (a fill, move or take-back) and `POST /api/envelopes/fill` (several fills), views
  `/api/views/envelopes` (list with Unallocated) and `/api/views/envelope/{category_id}` (balance and register). The
  reads `GET /api/envelopes/` and `/api/envelopes/{category_id}`, and editing or deleting a fill, were built in step 2
  and removed in the 2026-12-19 code audit: no app used them. Assistants: `get_envelopes`, `get_envelope`, `fill_envelope`,
  `move_envelope_money` replace `get_budget`, `assign_to_category`, `move_budget_money`,
  `copy_budget_from_previous_month`. Backup gets `envelope_moves` (an older file's plan rows become fills).

## Build order

1. This page and AGENTS.md (docs only). Done (PR 128).
2. **Built (2026-12-17):** `envelope_moves` (migration `f7a9c1e3b5d8`), `EnvelopeService` (`services/budget/envelope.py`),
   `/api/envelopes`, the assistant tools `get_envelopes`, `get_envelope`, `fill_envelope`, `move_envelope_money`
   (the old budget tools stay until step 3), backup (`envelope_moves`), category merge and delete. Until the apps move,
   each `budget_allocations` row counts as a fill (negative: a take-back) on the 1st of its month, so the Budgets page
   and the envelopes agree on what was put in; step 3 turns those rows into stored fills and drops the table.
   Still to do on the server with step 3: the views, the migration of the plan, removing `/api/budget` months.
3. Web, iOS and Android screens as in the mock-ups. **Web built (2026-12-17):** `features/envelopes`, the views
   `/api/views/envelopes` and `/api/views/envelope/{category_id}`, the tab renamed Envelopes. **iOS built (2026-12-19):** `ios/Finode/UI/Envelopes/Envelopes.swift`, the Envelopes tab in
   Budgets' place (envelope symbol, quick action renamed). **Android built (2026-12-19):** `ui/envelopes/Envelopes.kt`, the
   Envelopes tab in Budgets' place (shortcut renamed).
4. **Built (2026-12-19):** migration `a8c0e2f4b6d9` turns every `budget_allocations` row into a fill (a negative one
   a take-back) on the 1st of its month, noted "From the monthly budget", and drops the table (its downgrade folds
   those moves back into monthly rows). Gone: `PUT /api/budget/categories/…`, `POST /api/budget/move` and
   `/api/budget/copy`, the views `/api/views/budget` and `/api/views/budget-move`, the assistants' `get_budget`,
   `assign_to_category`, `move_budget_money` and `copy_budget_from_previous_month`, and the old Budgets screens,
   Assign and Move sheets on all three apps (`/budget` and `/budget/move` open Envelopes on the web). A category's
   page keeps its card for the month and leads to its envelope ("Fill or move money"). `BudgetService` stays as a
   read-only month seen through the envelopes (`BudgetService`: what was put into each that month, spent from it and
   what is in it at the month's end); Home, the widget and a category's page read it (its own `GET /api/budget/`, which
   no app read, went in the code audit the same day). Home's "left to spend" is
   **Left in envelopes** (the owner's choice, 2026-12-19): the sum of the envelopes above zero, short ones not counted
   (they show under Watch), with the same bar, pace and per-day figure. Spending still shows before the first fill,
   but comes out of no envelope. A backup's `allocations` is written empty; an older file's are restored as fills.
5. **Built (2026-12-19): the words and the Categories screen.** Every app says "envelope" for a spending category:
   the form ("Add envelope", "Edit envelope", "Envelope added"), the pickers (the "Expenses" group shows as
   **Envelopes**; "＋ New envelope"), the Add page's tile and split lines, the category page's kind line ("Envelope"),
   Restore and Delete, the "to categorise" sheet ("not filed yet", "Everything is filed") and the server's messages.
   The Categories screen lists only **income categories**, with a line pointing to Envelopes; an envelope is added
   from the Envelopes page (web: "Add envelope" after the list; phones: + in the bar) and edited or deleted from its
   own page's "…" menu (Edit envelope, Spending by month, Delete envelope on the phones; the web's form holds Delete).
   The server's picker group keys stay `Expenses`/`Income`, since clients key on them. The phones' Transactions
   filter keeps a short "Category" segment; the web's reads "Envelope or category".
