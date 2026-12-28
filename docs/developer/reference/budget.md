# The budget

A month read through the envelopes, categories, Coming up and the to-do bell. Dates in headings are when a decision was made. Moved out of CLAUDE.md on 2026-11-07; the rules summary is in `AGENTS.md`.

## How the budget works

The budget is classic envelope budgeting (the owner's choice, 2026-12-17). This section is the model; the ones after it
say how it is kept and read. It gathers what three plans agreed step by step (the budget boundary, 2026-12-02; classic
envelopes, 2026-12-17; categories as accounts and envelopes apart, 2026-12-19), all built; the plans themselves are in
git history, and why it was chosen is in [decisions.md](../decisions.md).

### What is inside

**The type of an account decides, for good.** Cash and Credit are inside the budget, Reserve and Loan outside, contacts'
accounts under each type included ([ledger.md](ledger.md), "The account types"). There is no in-budget choice, so no
account ever moves across the edge and no past month changes because of one. An entry is one of three kinds:

| Kind | For example | For the budget |
|---|---|---|
| Within the budget (Cash ↔ Credit, contacts' accounts there) | paying the card's bill, settling up | nothing |
| Across the edge | spending, a SIP, an EMI; a salary, money borrowed or redeemed | what left is split across envelopes; what came in raises Unallocated |
| Outside it (Reserve ↔ Loan, loan interest, a salary's EPF part) | interest added to a loan | never counted |

An entry that crosses partly (a salary paid into the bank and EPF at once) counts only for what entered or left Cash and
Credit (`envelope_split.mixed_shares`). Crossing the edge needs no category: a SIP is a transfer between two accounts.

### Categories and envelopes are two unrelated things

| | Category | Envelope |
|---|---|---|
| Answers | what was the money for, where did it come from | which part of the budget paid |
| Lives | in the books: an account one level under a root, `Expenses:Groceries`, `Income:Salary` | in the budget's own ledger, filled and moved between |
| On an entry | zero or more, each with an amount (its lines) | zero or more, each with an amount, only when money crosses the edge |
| Read by | reports, a category's page, the export | balances, Unallocated, Left in envelopes |

Neither is derived from the other, and nothing links them (the owner's rule, 2026-12-19). They are called Income
categories and Expense categories, never earning or spending ones. What an entry leaves open waits, and nothing is refused
for it: a line on the `Expenses` or `Income` root waits to be categorised, an outflow in no envelope lowers Unallocated
and waits to be filed. Both can be said while recording (`EntryForm.envelopes`, saved with the entry: left out, a new
entry waits and a changed one keeps its split; `[]` says none), later from the entry's page, or from **To sort**.

- 1,000 at the shop from HDFC: categories Groceries 600 and Household 400; envelopes Food 700 and Home 300.
- A SIP of 5,000 from HDFC into a fund: no category; envelope Savings 5,000.
- A hospital bill of 1,00,000, 20,000 of it from HDFC and 80,000 from a deposit: Medical 1,00,000; 20,000 left the budget,
  so Health 20,000.
- A dinner of 1,000 paid from HDFC, 500 of it owed by Asha (her account under Cash is inside): 500 left the budget.

### How an envelope behaves

- **A balance carries forward for ever.** Nothing resets on the 1st. An envelope spent below zero stays short until money
  is moved in, and spending on a card is treated as spending cash (the owner's simpler choice; YNAB's card rule is not
  copied).
- **Unallocated** is the money in the budget's accounts that is in no envelope yet. It can go below zero (more put into
  envelopes than there is), and then shows red with **Take back**.
- **A fill** moves money in from Unallocated, **a take-back** returns it, **a move** goes between two envelopes; each has
  a day, and one dated ahead counts from its day. Taking out more than an envelope holds asks first (`allow_short`).
- **A refund** raises Unallocated unless it names the envelopes it gives back to.
- **Closing an envelope** sends what is left in it to Unallocated, as a take-back dated that day.
- **Editing an entry** keeps its split while it fits; an edit that leaves the split bigger than what left the budget is
  refused with both figures, and an entry that no longer crosses the edge drops it.

### Known limits

- A savings account is Cash, so an emergency fund in it needs an envelope. Keeping it out of the budget means a Reserve.
- A loan's balance drifts unless an EMI is split into principal and interest, or is corrected to the lender's statement.
- A house, a car or jewellery has no type, so net worth leaves it out, and Reserve accounts stay at what was paid, so it
  shows no growth.

## The budget ledger (2026-12-22)

The budget is a ledger of its own, in the same book as the accounts (the owner's rule; migration `f3b5d7c9e1a4`,
models in `models/envelope.py`):

| Books | Budget | One row is |
|---|---|---|
| `accounts` | `envelopes` | an envelope |
| `transactions` | `moves` | money moving between envelopes on a day (`date`, `note`, and `transaction_id` when an entry caused it) |
| `postings` | `legs` | what the move did to one envelope: `amount` above zero reached it, below zero left it |

A move's legs add up to zero, and an envelope's balance is the sum of its legs. There is no debit or credit side: every
envelope is the same kind of thing. All three carry `book_id`, and the database refuses a leg whose move and envelope
are in different books, a second leg for an envelope in a move and a second move for an entry.

**finode's own envelopes** (`envelopes.system_key`, `SYSTEM_ENVELOPES`) are made with every book
(`BookRepository._create`): **Unallocated** holds what is in no other envelope and is the one the person sees;
**Credit Dues** (below) holds what is owed on Credit; **Inflow** and **Outflow** stand for everything outside the budget
and are never shown. None is listed with the person's, and every route and tool that changes an envelope answers as if
they did not exist (404), so nobody can rename, close, delete, merge or spend from them; only Credit Dues takes the
person's moves (below). An envelope of one's own cannot be called Unallocated or Credit Dues.

**Credit Dues** (2026-12-23, the owner's rule and name; migration `d8f2a6c4e1b3`) holds what is owed on the
`Liabilities:Credit` accounts, what one owes contacts there included. Entries fill it: spending on a card moves the money
there from the envelope that paid (or Unallocated), paying the bill takes it out, and a refund on the card lowers it.
So **Unallocated, the envelopes and what is owed together are what the Cash accounts hold** (what contacts owe
included). A card overspent from its envelope still leaves that envelope short, as cash does.

**Living on credit** (the owner's rule, 2026-12-23): the person may also move money out of Credit Dues into an envelope
(or Unallocated) and back, by the usual moves (`/envelopes/moves`, `/envelopes/fill`, `fill_envelope`,
`move_envelope_money`). What is owed (`owed`, `EnvelopeRepository.credit_owed`: the entries' legs alone) stays apart
from what it holds (`balance`: every leg, the person's moves too). Holding less than is owed it is **short** by the gap
(`to_cover`), like any other envelope: listed first under Short with Cover, counted in `short_total`, and taking out more
than it holds above what is owed needs `allow_short`. `in_envelopes` counts what it holds above what is owed (below
zero: its shortfall), so `cash - in_envelopes` is still Unallocated. Holding more than is owed, or a card paid beyond
what was owed (both below zero with no moves), is not short. It is still never renamed, closed, merged, deleted or put
in an entry's split, never in the API's `short` and `rows` lists (those are offered in splits), nor in the Fill
envelopes sheet. Its page (`/views/envelope/{id}` with `system`) has lines `reserved` and `repaid` and the person's
`fill`, `take_back`, `move_in` and `move_out`, Fill (Cover while short) and Move; another envelope's page offers it in
the Move sheet as `credit`, apart from `others` (merging). It is shown to anyone with a Credit account of their own,
something owed or money in it. Choosing Credit Dues on an entry is not built: move money out of it, then spend from
that envelope. The conftest check asks after every test that the entries' legs hold what is owed.

**An envelope is a name and an optional note.** It has no icon and no colour since 2026-12-23 (migration `c1e7a9d4f2b8`,
the owner's rule): those are a category's. A backup from before still restores; its envelopes' icons are passed over.

| What happens | Legs |
|---|---|
| Salary of 88,000 | Inflow −88,000, Unallocated +88,000 |
| Fill Groceries | Unallocated −10,000, Groceries +10,000 |
| Spend 1,000 from the bank, 700 of it from Groceries | Groceries −700, Unallocated −300, Outflow +1,000 |
| Spend 1,000 on a card, 700 of it from Groceries | Groceries −700, Unallocated −300, Credit Dues +1,000 |
| Refund of 200 to Groceries | Inflow −200, Groceries +200 |
| A SIP of 5,000 from its envelope | SIP −5,000, Outflow +5,000 |
| Pay the card 1,000 from the bank | Credit Dues −1,000, Outflow +1,000 |
| Move money between two Cash accounts | none |

**The two ledgers stay in step** because one place writes both: `TransactionRepository` writes, changes and deletes an
entry's move with its lines (`write`, `update`, `replace_lines`, `delete`, over `EnvelopeRepository.post_entries`), so
the apps, imports, contacts' bills and assistants cannot forget it. A restore that converts an older
file changes lines and account types in bulk and then calls `repost_all`. `EnvelopeService.out_of_step` names any entry
whose move says something else; `check_books` reports it (`budget_agrees`), and `tests/conftest.py` asks it after every
test. While there is none, Unallocated and the envelopes together hold exactly what the budget's accounts do
(Cash less what is owed on Credit).

A backup (still version 10) carries the person's fills and moves (`envelope_moves`, an empty side for Unallocated; a
side may be `credit_envelope_id`, Credit Dues, since 2026-12-23, mapped to the new book's own on restore) and
each entry's split; the rest follows from those on restore. The API and the assistants kept their shape.

**Merging two envelopes** (2026-12-22, `EnvelopeService.merge`, `EnvelopeRepository.merge`;
`POST /api/envelopes/{envelope_id}/merge`, the assistants' `merge_envelopes`): the legs of the one that goes become the
other's, and it is deleted. A move that has a leg in both gets one with the sum (an entry split across the two); a
person's move between the two would say nothing and goes. So balances on every day add up, a shortfall carries over, and
Unallocated, the entries and their categories do not change. The one that stays keeps its name, icon, colour and note.
A closed envelope may be folded away but not merged into. `dry_run=true` answers what would move: every app shows it
before the person confirms. Tests: `tests/budget/test_merge_envelopes.py`.

## A month read through the envelopes (2026-12-19)

Classic envelopes are the budget, apart from categories since 2026-12-19 (above; `services/budget/envelope.py`).

**An entry's split** (its move's legs on the person's envelopes, `services/ledger/envelope_split.py`): an entry's budget flow is what its budget
accounts (every Cash and Credit account, contacts' included, `account_types.in_budget`) gained or lost
together. Money that left the budget is split across envelopes by amount, when it is recorded or later, together at
most what left; money that came in (a refund) may name the envelopes it gives back to. A split is never derived from
the categories: a category says what the money was for, an envelope where it came from. Editing an entry keeps its
split while it fits, drops it when the entry no longer crosses the budget's edge or crosses it the other way, and
refuses an edit that leaves the split too big. What left the budget and is in no envelope comes out of Unallocated and waits
on `/views/to-sort` (counted from the first fill). The part of an entry against `Opening Balances` waits for nothing
(the owner's rule, 2026-12-23): what a card already owed when it was added, or a balance adjusted down, is not spending,
so Unallocated takes it and it is in no To sort list, count or month's *unfiled* (`EnvelopeRepository.unfiled`).

`services/budget/budget.py` (`BudgetService`) reads one month of them, for the month's view (`/api/views/home`, read by the phones' widgets: Left in envelopes, the bar, the pace and
per-day figures, Watch, Where it went) and changes nothing:

- *assigned*: what was put into an envelope that month (fills and moves in, less moves out and take-backs);
- *activity*: what its split took from it in entries dated that month, less what refunds gave back; for the current
  month only up to today (what is dated later is not there until its day);
- *available*: what is in the envelope at the month's end, everything put in up to then less everything spent;
- *unfiled*: what left the budget that month in no envelope; it counts in the month's activity, in no line, and
  shows last in Home's Where it went as "In no envelope".

**Reserve and Loan** are outside the budget: an EMI, a SIP or
a deposit into one leaves the budget (labelled by the category on its Reserve or Loan line, and split across envelopes
like any other money that leaves), and money coming out of one into Cash or Credit carries an earning category
(Borrowed, Redeemed) and raises Unallocated. A person's Cash and Credit accounts are inside
the budget like Credit (step 4): a bill a friend paid counts on its own day, lending and settling up are transfers,
what contacts owe you counts in Unallocated (what you owe them takes from it), and forgiving a debt is spending or
earning under a category (the spending waits to be filed in an envelope).

**Gone (2026-12-19):** the monthly plan (`budget_allocations`, migrated into fills on the 1st by `a8c0e2f4b6d9`), the
Budgets page, assigning a month, Move money, Copy last month's amounts, Ready to assign and its reset of overspending,
the card reserve block, assigning ahead to later months, and their routes (`/api/budget/…`, `/api/views/budget`,
`/api/views/budget-move`) and assistants' tools (`get_budget`, `assign_to_category`, `move_budget_money`,
`copy_budget_from_previous_month`). The read-only `GET /api/budget/`, `/api/budget/coming-up` and `/api/todo/`, which no
app read, went in the code audit the same day. Their history is in git ([removed.md](removed.md)).

**Reports** (`ReportService`): the breakdown and `summary.spent` are **by category**; `summary.cash_on_hand` is the Cash
accounts' balances with Credit taken off (Reserve and Loan left out). They have no route of their own: Home, Accounts
and the assistants read them.

## Coming up (2026-11-02, `feature/coming-up`)

What is dated after today is not in the budget's figures until its day, so it has one list: `ComingUpService` (`services/budget/coming_up.py`, `schemas/coming_up.py`) lists the **entries dated ahead** up to the end of this month (or `through`, at most 366 days ahead), keeping only what touches an account of the budget, soonest first; `total` is left out when money coming in and going out are mixed. `GET /api/views/coming-up` (the Coming up screen, `services/pages/coming_up_view.py`, names resolved with `AccountIndex`). An account's page says what its balance will be after the entries dated ahead (`balance_after`, the running balance of the last one). Tests: `backend/tests/budget/test_coming_up.py`, `backend/tests/api/test_api_small_views.py`, `backend/tests/e2e/test_small_pages.py`.

## The to-do bell (2026-10-30)

A bell in the top bar (a count beside it; in the sidebar on wide screens, "To do") opens a bottom sheet of **what needs a decision now**, worked out on the spot (`TodoService`, `backend/finode/services/pages/todo.py`; `GET /api/views/todo`; nothing is stored, so there is nothing to read or dismiss and an item goes when it is fixed): **each Credit Card bill due within 5 days or overdue and still unpaid** (`AccountService.bills_due`, `cards.DUE_SOON_DAYS`; "Visa bill is due in 2 days" / "overdue by 2 days", the amount and due date, **Pay bill** → the Add form for that account and amount; it goes when the bill is paid; no account is read while none has its days set). The app reads `/api/views/todo` after the screen has loaded, so nothing waits for it. (Payments with no category and accounts left out of the budget were items until 2026-11-22: every account is in the budget now.) A new kind of to-do belongs in `TodoService`, `TodoRead` and `features/todo`. Tests: `backend/tests/e2e/test_small_pages.py`, `backend/tests/api/test_api_small_views.py`.

## Category icons (2026-11-24)

Every category has an icon (`budget_categories.icon`, migration `b2d4f6a8c0e1`) from a fixed set: `backend/finode/category_icons.py` holds the names in five groups (Food and home, Getting around, Health and family, Fun and shopping, Money: 107 icons; 49 added on 2026-11-30) and `shared/icons/category-icons.json` the drawings, copied from Lucide 0.460.0 (ISC; `category-icons.LICENSE`); `tests/guards/test_category_icon_set.py` holds the two equal. **A new category must name its icon** (`CategoryCreate.icon`; the form, `POST /api/categories/` and `create_category`); an unknown name, or one of the five system marks, is refused: "'rocket' is not one of finode's category icons". The migration gave every existing category the generic `tag`; the built-in Uncategorised has `circle-dashed` and keeps it ("the built-in Uncategorised keeps its icon"). Merging keeps the icon of the category that stays. Older backups and journals without icons get `tag` ([data-and-ops.md](data-and-ops.md)). There is no CHECK on the column: the set grows, and the services check the name.

**Which icon a row leads with** is decided once, in `services/ledger/row_icon.py` (`row_icon`), never in the app: an opening balance or adjustment is `flag`; otherwise the lines on Expenses or Income decide (one category: its icon; several, an uncategorised line counting as one: `layers`; only uncategorised: `circle-dashed`); with no such lines, an entry with a contact's account (a loan, a settlement) is `user`, anything else a transfer, which leads with the type icon of the account the money went into (the debit side: paying the card from the bank is `credit-card`; since 2026-11-24, [ledger.md](ledger.md)), or `arrow-left-right` when that account has no type. The rule does not depend on whose list the row is in, so in the receiving account's own list a transfer shows that account's type (on the card's page, the bill paid from the bank is the card). A shared bill therefore shows its category. Every list of entries carries it (`RowRead.icon`, `UpcomingRead.icon`, `RegisterRowRead.icon`, `ComingRowRead.icon`), as do a month's lines (`BudgetLine.icon`), the Categories rows and the pickers' category options; a category's own page leads with its icon once, in the row's tile beside its name, and its entries carry none. The icon comes from the category rows each view already reads: no extra query.

## Budget categories (2026-10-29)

**Since 2026-12-20 (migration `d1f3b5a7c9e2`) a category is an account** one level under Expenses or Income, and `budget_categories` is gone: what follows is the history, read it with "How the budget works" above beside it. Kinds are `expense` and `income`, the built-in Uncategorised is the root itself, and crossing the budget's edge needs no category.

The budget used to plan against Expenses accounts, so an EMI or a SIP needed a made-up account (`Expenses:EMI:Loans`) to hang a plan on. A category is now its own thing, a label on the lines of an entry, apart from the books' account names. Built on `feature/budget-categories` in eight phases; plan and decisions in the owner's artifacts.

- **Model (migrations `c7e9a1b3d5f8`, `e4a6c8d0f2b3`, `f5b7d9e1a3c4`).** `budget_categories` (`id`, name, `kind` **spending|earning**, `parent_id` for two levels until 2026-11-23 (categories are one flat list since: migration `a1c3e5f7b9d2` dropped it; an older file's subcategories are flattened on the way in by `services/data/flatten.py`: each becomes a category, a group with nothing of its own goes, a clashing name takes its group's name), `system_key` for the built-in Uncategorised, `closed_on`); `postings.category_id` (what the line was for), `budget_allocations.category_id` (the plan), recurring `category_id` (rule and rows). **Books are pure (2026-10-31, `feature/pure-books`):** a category has no account behind it. The ledger's other side of an expense or an income is the root `Expenses` or `Income` account itself (the only roots that take postings, `GROUP_POSTING_ROOT_NAMES`), and the line carries the category. Nothing can be made under Expenses or Income (`AccountService._validate_parent` refuses: "hold categories, not accounts"); `accounts.category_id`, the books-account feature (Settings › Books accounts) and `breakdown?by=account` were removed. The migration moved the lines of every former mirror account to the root (category kept), repointed recurring rules, deleted the mirror accounts and **refuses, changing nothing, if a non-mirror account exists under Expenses or Income**; it compares each category's monthly totals, every other balance and the both-sides count before and after, was rehearsed on a restored production dump (151 -> 61 accounts and back) and can be undone. Category ids equal the old account ids, so old category links keep working.
- **A line names an account, or only its category.** `PostingCreate.account` may be left out when the line names its `category`: `TransactionService._fill_accounts` posts it to Expenses (a spending category) or Income (an earning one). A **category id where an account id goes is refused** (404 "account … not found"; it was accepted for a day after the migration, to keep old clients working, and removed on `feature/remove-bridges`). The transactions `account` filter takes accounts only; `category` filters by label. The Add screen picks an expense or income by its category in the row (`EntryRow.choice`); `EntryService.postings` (`category_places`) turns that choice into the Expenses/Income account plus the category before the transaction service sees it. A line on Expenses or Income with no category becomes Uncategorised (`TransactionRepository._line_categories`, `CategoryRepository.ensure_uncategorised`); a category must fit the line (`_check_categories`: spending on Expenses or a payment out of the budget, earning on Income, nothing on Equity). An entry may not have the **same account and, on Expenses/Income, the same category** on both sides. `CategoryService` (`services/ledger/category.py`) is standalone: create, update (rename, note), close, reopen, delete-or-close (an unused category is removed with its plan, one with lines or a rule is closed), merge, `register`; API `/api/categories/` incl. `GET /{category_id}/register`; the app's screens are `features/categories` (`/api/views/categories…`, `/api/views/category-form`). The Add screen's pickers get `PickOption`s (`posting_groups`, `category_groups` in `services/pages/pickers.py`; groups "Expenses" and "Income" for the categories); lists name a line on Expenses/Income by its category (`AccountIndex.line_name`, `AccountService._counter_name`); the trial balance and the assistants write it as the journal would (`Expenses:Groceries`). **Assistants:** `mcp_server/accounts.py` keeps accounts and categories apart: `AccountIndex` finds accounts only (and names categories for display, `where`), `CategoryIndex` finds categories, and `Places.find` turns the text of a from/to place or a row into an account or a category (`Place`), refusing a name that fits both or several; the money-moving tools build lines with `_sides`, `_postings`.
- **Files.** Backup **version 5** has a `categories` list (lines and rules carry the category; plan rows `category_id`, read from `account_id` in older files); an older file's Expenses/Income accounts become categories on restore (`BackupService._upgrade`). The ledger export writes a category as `Expenses:Groceries` (declared and used; an older journal's `Expenses:Food:Groceries` is flattened on import); the import turns any path below Expenses or Income into a category (`new_categories` in the summary) and a `; category: EMI` label on a loan line into a spending category (or an earning one, `; category: Redeemed`, on money coming out of a Reserve or a Loan; a line between the budget and one of them without a label is refused); the CSV has a `category` column. Deleted-for-good categories are not restorable (a category with history is closed and restored with Restore).
- **Required or not.** Since 2026-12-13 (the owner's rule: categorising is a separate step from recording) an expense or income may be saved with no category: its line goes to Uncategorised (`EntryService.check_blank` refuses a blank row only when a person is on the entry). It is filed later from its own page, opened from To sort (`services/ledger/categorise.py`: `waiting_by_entry` for the list and its count, `set_split` for the entry's page; entries with a contact's account are refused there, a shared bill aside). Since 2026-12-15 what crosses the budget's edge may be left out too: its Reserve or Loan line is saved as Uncategorised (spending going in, earning coming out) and waits on the same list (a contact's Outside account still needs one); what stays outside takes none. **The Add screen offers a category and an envelope, both optional** (2026-12-24, the owner's rule; from 2026-12-15 until then it asked for neither). A transfer between two accounts needs none: both are in the budget. Imports, the API and assistants use the accounts' categories or the built-in Uncategorised (`CategoryRepository.ensure_uncategorised`, made on demand; found by `system_key`, not name).
- **Where it shows.** The Add screen's card (**Category**, optional; [ui-pages.md](ui-pages.md)), an entry's own page, the Categories screen.
- **The category is a chip (2026-10-29).** On the Add form the category side of an expense or income is **a chip after the accounts, with its amount beside it** (`.txn-side.cat-side`, `onCategories` in `recomputeTxn`; `applyKind` puts the category section after the account one and hides the swap button, which a category and an account do not share): the chip (`.row-pick.pill`, a tag glyph; **an account is the same pill with a bank glyph**, 3rem tall and as wide as its column, "Account…" / "Category…" when empty) is the first row of the From/To logic, so one category holds the whole amount in grey and **typing less splits it naturally** (a row for the remainder appears, "left to allocate" speaks); removing down to one row gives that category the whole amount again. There is no "Split across categories" link (built and removed the next day at the owner's request: splitting must happen as you type). A payment into a loan or fund shows its Category as the same pill (hidden together with its select) with a "No category" choice. **The category sheet is a grid of tiles** (`.filter-options.grid`, two columns, the chosen one inverted, and a chosen account or category reads as its own name on the chip, never as "Food › Dining"), the account sheet a list with balances; "how much is left this month" under each tile was mocked and not built (it needs the budget on every Add page).
- **Files and API.** The backup (version 4 and later) carries each line's, rule's and row's category (a file before maps every line to its account's category) and `category_key` for Uncategorised; the ledger export writes `; category: EMI` on a line whose label its account does not say, the import reads it back, the CSV has a `category` column. `/api/categories/` (list, create, get, patch, close, reopen, delete, merge), `category` on posting lines; assistants have `list_categories`, `create_category` (write level) and `update_category`, `close_category`, `reopen_category`, `merge_categories` (manage level), and a `category` parameter where a line or rule is written. `category_id` is the audit's parameter name for a category id.
