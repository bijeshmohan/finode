# Categories as accounts, envelopes apart (agreed 2026-12-19, being built)

> **Since 2026-12-22 (migration `f3b5d7c9e1a4`):** `envelope_moves` and `envelope_spends` below are now `moves` and `legs`, the budget's own ledger in the person's book ([reference/budget.md](reference/budget.md)). The rules on this page hold.

**Status: agreed with the owner; step 2 (envelopes apart, server and the web's envelope pages) built 2026-12-19;
step 3 (categories as accounts on the server) built 2026-12-20.**
This page is the target. Until a step below is marked done, the
code, [envelopes.md](envelopes.md) and the reference pages describe how finode works today, and their rules still hold.
Each step updates its reference pages, `AGENTS.md` and [removed.md](reference/removed.md) when it lands.

The owner's words (2026-12-19): *"model Income and Expense categories as leaf accounts (one-level deep) under
corresponding root accounts"* and *"Categories and Envelopes are 2 unrelated concepts, don't try to mix them! A user can
assign zero or more categories to an income/expense transaction and assign amounts to each category. Similar way a user
can also assign one or more envelopes with amounts for each when the transaction results in a budget outflow."*

This undoes two earlier rules: "categories are not accounts" (2026-10-31, pure books) and "envelopes replace spending
categories" (2026-12-17). Two questions are answered by two separate things:

| | Category | Envelope |
|---|---|---|
| Answers | what was the money for, where did it come from | which part of the budget paid |
| Lives | **in the ledger**: a leaf account `Expenses:Groceries`, `Income:Salary` | **outside the ledger**: its own table, filled and moved between |
| On an entry | zero or more, each with an amount (postings) | one or more, each with an amount, only when money leaves the budget |
| Read by | reports, the books, the journal export | the budget: envelope balances, Unallocated, Home's "Left in envelopes" |

Neither one is derived from the other. A category never picks an envelope, an envelope never implies a category, and
nothing links them.

## Categories

- **Naming (the owner's rule, 2026-12-19): Income categories and Expense categories**, never "earning" and
  "spending" categories, in every app, message, API field, assistant tool, doc and in the code. The kind is the
  root the category sits under (`Income` or `Expenses`), so the `kind` column with `spending`/`earning` goes; where an
  API or file still names the kind it says `income` or `expense`.
- **A category is an account**, one level under the `Expenses` or `Income` root: `Expenses:Groceries`,
  `Income:Salary`. Nothing deeper (no subcategories: groups of categories stay removed), and a category holds no
  accounts. A name is unique under its root, capitals aside, like every account.
- It has no account type (`accounts.type` stays null; the "every account has a type" rule is for what sits under
  Assets and Liabilities). It keeps what a category has today: **icon** and **colour** (new columns on `accounts`,
  set only on categories; the icon from the fixed set, `category_icons.py`), closed or open. **Nothing else: no note** (the owner's choice, 2026-12-24).
- **An income or expense entry splits its amount across zero or more categories**, each a posting with its own
  amount. That is plain double entry: 1,000 at the shop is 600 on `Expenses:Groceries` and 400 on
  `Expenses:Household`.
- **Zero categories** means the line posts to the root itself (`Expenses` or `Income`, which keep taking postings,
  `GROUP_POSTING_ROOT_NAMES`). The root's own lines are what waits to be categorised; there is no built-in
  Uncategorised any more. Part of an entry may be categorised and the rest left on the root.
- A category is used wherever money really came from or went to, inside the budget or not: loan interest may go to
  `Expenses:Interest`, interest earned to `Income:Interest`. (Undoes the 2026-12-06 rule that money staying outside
  the budget takes no category: a category is now just where the money went.)
- **Crossing the budget's edge no longer needs a category.** A SIP from HDFC into a fund, an EMI paid from HDFC
  to a loan, money redeemed from a fund: these are transfers between accounts. What the budget needs to know about
  them, it learns from their envelopes. `_check_crossing`, the earning/spending kinds on Reserve or Loan lines and
  `mixed_shares`' category handling go.
- Reports (spending breakdown, a category's page and its months) read postings on the category accounts.
- Merging, closing, reopening and deleting a category are the account operations (`AccountService.merge` and the
  rest), so a category merge is an account merge.

## Envelopes

An envelope stays what [envelopes.md](envelopes.md) describes (an account outside the ledger with a balance, a
register, dated fills and moves, **Unallocated**, no monthly reset, short ones stay negative till covered), except
that it is **its own thing**, no longer a spending category.

- **New table `envelopes`**: `id`, `user_id`, `name` (unique per person, capitals aside), `icon`, `colour`
  (both gone since 2026-12-23: only categories have them), `details`, `closed_on`. `envelope_moves` points at it (`from_envelope_id`, `to_envelope_id`; null = Unallocated).
- **The budget's edge.** The budget's accounts are Cash and Credit, people's accounts under them included. An entry's
  **budget outflow** is what left them in that entry: the sum of their credits minus their debits, when positive.
  Moves wholly inside (paying the card from the bank) have none. Spending on a card is an outflow, as cash is.
- **New table `envelope_spends`** (name to settle when built): `id`, `user_id`, `transaction_id`, `envelope_id`,
  `amount` (> 0). **An entry with a budget outflow is split across one or more envelopes**, each with an amount; their
  sum is at most the outflow. Each line lowers its envelope's balance on the entry's date.
  - 1,000 at the shop from HDFC: Food 700 + Home 300.
  - A SIP of 5,000 from HDFC into a fund: Savings 5,000 (no category: it is a transfer).
  - A hospital bill of 1,00,000, 20,000 from HDFC and 80,000 from a fixed deposit: `Expenses:Medical` 1,00,000;
    budget outflow 20,000, split into envelopes (Health 20,000).
  - A shared dinner of 1,000 paid from HDFC, 500 owed by Asha (her account under Cash is in the budget): outflow 500.
- **Money coming into the budget** (salary, a refund, money redeemed from a fund) raises **Unallocated**. A refund
  may instead name the envelopes it goes back to (the same table, the entry's **budget inflow** as the limit): the
  owner's default to confirm; by default a refund lands in Unallocated.
- **Recording can file too** (the owner's rule, 2026-12-24, replacing "recording and filing are apart" of 2026-12-15).
  The Add screen offers categories and envelopes, both optional and never derived from each other. What is not split
  waits: an outflow not fully in envelopes lowers Unallocated, and an income or expense line on a root waits to be
  categorised. Both are filed later from the entry and from the "to sort" card on Envelopes. `EntryForm.envelopes` is
  saved in the same write as the entry (`services/ledger/envelope_split.py`): left out, a new entry waits and a change keeps its
  split; `[]` says none.
- **Editing an entry** keeps its envelope split while it still fits. If an edit makes the outflow smaller than the
  split, the save is refused with a message ("the envelopes hold 1,000 but 800 leaves the budget"); the edit screen
  shows the split to fix in the same step. An entry that no longer leaves the budget drops its split.
- Envelope balance = fills and moves in − moves out − envelope spends (+ refunds named to it). Unallocated = the
  budget accounts' balance − the sum of envelope balances. Home's "Left in envelopes" is unchanged.

## Moving from today

One migration, rehearsed on a copy of the owner's books, with a check that nothing moves:

1. **Envelopes:** every spending category becomes an envelope with the same name, icon, colour and id; every
   `envelope_moves` row keeps pointing at it. Closed categories become closed envelopes.
2. **Envelope spends:** for each entry, what each spending category counts today in the budget (`activity`,
   `mixed_shares` included) becomes an envelope spend of that envelope. Uncategorised spending becomes no spend
   (still unfiled). So **every envelope balance and Unallocated are the same after as before**; the migration
   compares them and refuses if one differs.
3. **Category accounts:** every category (both kinds, Uncategorised aside) becomes an account under its root with
   the same name, icon, colour and id. Each posting on the Expenses or Income root moves to its category's account;
   an Uncategorised one stays on the root. A spending or earning category on a Reserve, Loan or contact line (SIP,
   Redeemed, EMI) is dropped: that entry is a transfer now, and its envelope spend (step 2) keeps the budget whole.
   Recurring rows move the same way. Every account balance, the trial balance and each category's monthly totals are
   compared before and after.
4. `postings.category_id`, recurring `category_id` and `budget_categories` are dropped. The downgrade rebuilds them.

Backups get a new version: `envelopes` and the envelope spends; categories are accounts. An older file goes through
the same steps on restore. The journal export writes categories as the accounts they are (`Expenses:Groceries`, as
today) and an envelope split as a comment on the entry (`; envelopes: Food 700, Home 300`), which the import reads
back.

## What each app shows

- **Add** records the accounts and the amount only, as today.
- **An entry's page and Edit** get two parts: **Categories** (zero or more, amounts that add up to the expense or
  income; the rest stays uncategorised) and **Envelopes** (only when money leaves the budget; amounts up to the
  outflow; "left to put in an envelope" speaks as "left to allocate" does). Mock-ups first.
- **Categories** lists expense and income categories again (both, grouped by root), each opening its page.
- **Envelopes** stays as built; adding an envelope makes only an envelope.
- **Transactions filter**: Category and Envelope are two separate filters.
- **Assistants:** categories are accounts (`Expenses:Groceries` or `Groceries` wherever an account goes, as today);
  `record_transaction`, `record_split`, `record_transactions` and `update_transaction` take
  `envelopes=[{"envelope": "Food", "amount": "700"}]`; `list_envelopes`/`get_envelopes`, `create_envelope`,
  `fill_envelope`, `move_envelope_money` name envelopes. `create_category` makes the account.

## Build order

1. This page and `AGENTS.md` (docs only).
2. Server, part one: `envelopes` and envelope spends, migration steps 1, 2 and 4's envelope part; the budget reads
   envelope spends; API and assistants for envelope splits; backup. Categories still work as today meanwhile, but
   no longer drive the budget. **Built (2026-12-19):** tables `envelopes` and `envelope_spends` (signed: positive
   spent from the envelope, negative given back), `envelope_moves` naming envelopes (migration `b9d1f3a5c7e0`: each
   spending category but Uncategorised became an envelope with its id, and each entry's spends are what its category
   lines counted from the first fill on, mixed entries by `mixed_shares`, so no balance moved);
   `services/ledger/envelope_split.py` (the checks), `envelopes` on `POST`/`PATCH /api/transactions/` and the assistants'
   entry tools, `/api/envelopes/` (add, edit, close, reopen, delete), `/api/envelopes/entries/{transaction_id}` (read
   or set a split later), `/api/views/to-file` (replaced by `/api/views/to-sort` in step 5, removed 2026-12-25), MCP `create_envelope` and `set_envelope_split`; backup version 9
   (`envelopes`, each entry's split; an older file's split is worked out from its category lines). Home's Where it
   went ends with "In no envelope". The web's envelope pages use the new routes (Add envelope, Edit envelope).
   **Not yet:** `/api/entries` and the Add page take no split, so an entry made in the apps waits to be filed; the
   phones still read `category_id` on the envelope views and Home (step 5). Do not deploy this step alone.
3. Server, part two: categories as accounts (migration step 3 and the drops), the services, pickers, reports,
   assistants, import and export; the "to sort" card's view. **Built (2026-12-20):** migration `d1f3b5a7c9e2` gives
   `accounts` an `icon` and a `tint`, makes each category but the built-in Uncategorised an account one level under
   its root with the same id (kinds now `expense` / `income`), moves every labelled root line onto it, drops the
   labels on crossing lines (a crossing is a transfer now), checks every balance is unchanged, points
   `shared_expenses.category_id` (`splits` since) at `accounts` and drops `budget_categories`, `postings.category_id` and the recurring
   rules' and rows' category columns (it can be undone). A root's own lines are what waits: the roots read as the
   built-in Uncategorised (`system_key` `uncategorised.expense` / `.income`, id = the root's), which cannot be
   renamed, closed, merged or deleted. **The API keeps its shape for the apps until step 5**: a line still reads as
   the root plus `category_id` (`CategoryRepository.present`; `Posting.category_id` is a read-only column worked out
   from the line's account, `models/category.line_category`), a line written as the root plus a category is stored
   on the category (`CategoryRepository.target`), a category named on any other line is ignored, and
   `GET /api/accounts/` leaves the category accounts out (they are read through `/api/categories/`). Crossing the
   budget's edge needs no category anywhere (entries, imports, assistants, people's money; forgiving's category is
   optional and none waits on the root). Backup version 10 lists categories apart (with icons) and writes each line
   as root plus category; files 1 to 9 still restore. The ledger export writes category accounts as accounts
   (`Expenses:Food`).
4. Mock-ups of the entry page's Categories and Envelopes parts and the "to sort" card (web, iOS, Android).
   **Approved (2026-12-20)**, project files `categories-envelopes/`.
5. Web, then iOS and Android, as approved. **Built (2026-12-20):** `GET`/`PUT /api/transactions/{transaction_id}/categories`
   (`CategoriseService.split` / `set_split`: the whole split of an entry's expense or income across categories; what
   the parts leave waits on the root; not editable for an entry that mixes money in and out or is part of what was
   done with a person, with the reason), the entry view (`/api/views/transactions/{id}`) carries both parts
   (`categories`, `envelopes`), `/api/views/envelopes` counts `to_sort` (entries not all in envelopes or with a part
   on no category) and `GET /api/views/to-sort` lists them with what each still needs. On every app: the entry's page
   shows **Category** and **Envelope**, each with its rows and what is left ("None yet" with **Choose**, since
   2026-12-23); a tap on either opens its split (a sheet with a row per category or envelope and the live remainder: "All ₹1,000 is in envelopes");
   Envelopes shows "N entries to sort" under Unallocated, opening **To sort** (badges "Envelope · ₹300",
   "Category · ₹400"); the Categories page shows **Income** or **Expense** behind a sliding switch (the owner's rule,
   2026-12-20); envelopes are added and edited only through `/api/envelopes/`; the Add page asks no category on a
   crossing (since 2026-12-24 it takes the envelopes of one); the old Categorise sheet is gone. The phones read `envelope_id` on the envelope views. iOS and Android
   are checked by their CI builds only.
