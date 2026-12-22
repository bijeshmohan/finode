# The ledger

finode is a **double-entry** bookkeeping system. Every amount that moves is recorded as a transaction made of postings, and a transaction only exists if its debits equal its credits.

A person's ledger is kept in a **book** (`books`), one each for now: accounts and transactions belong to it, and the database refuses a posting whose transaction and account are in different books.

## Accounts are a tree

Each person has five system **root accounts**: `Assets`, `Liabilities`, `Equity`, `Income`, `Expenses`. They are created on first use (`AccountService._ensure_roots`) and cannot be renamed, moved or deleted. Every other account has a `parent_id`, so the type of an account is simply its root ancestor; nothing else stores a type.

```mermaid
flowchart TD
    A[Assets] --> Bank[Bank]
    Bank --> HDFC["HDFC (account)"]
    Bank --> SBI["SBI (account)"]
    A --> Cash["Cash (account)"]
    L[Liabilities] --> Card["Credit card"]
    E["Expenses (takes every expense)"]
    I["Income (takes every income)"]
    Eq[Equity] --> OB["Opening Balances (system)"]
```

**Assets and Liabilities** hold the accounts, each of a **type** (Cash under Assets, Credit under Liabilities; every one part of the budget) and sitting under that type's own parent account (`Assets:Cash:HDFC`), and **Equity** holds Opening Balances. **Expenses and Income are single accounts that nothing is made under**: an expense debits `Expenses`, an income credits `Income`, and the line says what it was for with a **budget category** (`postings.category_id`, a table of its own, one flat list: Groceries, Rent). A category is a label, not an account; there are no ghost accounts such as `Expenses:EMI:Loans`. The journal export writes a category as `Expenses:Groceries` so other ledger tools can read it.

Rules enforced by `AccountService`:

- **Root › account.** An account sits straight under its root (`Assets › HDFC`), its type a column (`accounts.type`), and holds no accounts; categories are one flat list.
- **Names** are trimmed, visible, on one line, at most 40 characters and cannot contain `:` (it is the path separator, as in `Assets:HDFC`). They are **unique under their root, capitals aside** (`_check_name_free`), because the paths name accounts in journal files and for assistants. A journal import is case-sensitive, like the format, and may create `Food` and `food` side by side.
- **Dates** a person can enter lie between 1 Jan 1900 and 31 Dec 2999 (`clock.FIRST_DAY`, `LAST_DAY`, the `Day` type). Past the ends the month arithmetic could fail, so the edges are refused with a message rather than allowed to break pages.
- **Text** never holds a NUL character (Postgres cannot store it); it is dropped on every write.
- **No posting to a root** except `Expenses` and `Income`, which take every expense and income.
- **Types.** The person gives every account its type; finode never picks one (an untyped account in an import, a restore or the migration is refused, named).
- **No reclassifying.** An account keeps its type, because changing it would silently change what its history means.
- **Opening Balances** is a system account under Equity. Opening balances and direct balance edits are posted against it. It cannot be renamed, moved, deleted or given a balance directly.
- **Closing.** A closed account keeps its history but cannot be posted to. Closing is refused while it holds a balance or a running recurring rule uses it. For a category the word is *Delete*: an unused one is removed for good, one with history is closed instead.

## Transactions and postings

```mermaid
erDiagram
    TRANSACTION ||--|{ POSTING : has
    ACCOUNT ||--o{ POSTING : receives
    TRANSACTION {
        date date
        string payee
        string note
        string created_via
    }
    POSTING {
        decimal amount "always positive"
        string side "DEBIT or CREDIT"
    }
```

A **posting** is an amount on one account, on the debit or credit side. Amounts are always positive; the side says the direction. A transaction needs at least two postings and **total debits must equal total credits**.

Which side raises a balance:

| Account type | Increases with |
|---|---|
| Assets, Expenses | debit |
| Liabilities, Equity, Income | credit |

An account cannot be on both sides of one entry (money cannot move from an account to itself); the same account on several rows of one side is an ordinary split.

So buying groceries with cash is: debit `Expenses` (labelled with the category Groceries), credit `Assets:Cash`, same amount.

`TransactionService._resolve` is where the invariants live: it checks that postings balance, that every account belongs to the person, that none is closed, deleted or a forbidden target, the decimal places the currency allows, and the per-person limits. The web form, the API, imports, recurring rules and the assistants all create transactions through this one service.

## Balances are derived

No balance is stored. An account's balance is computed from its postings (`AccountService._postings_by_account`, one query for every posting), counting entries dated **up to `as_of`**, which is today by default. Entries dated in the future therefore do not count yet, but the account's register still lists them (as "upcoming").

## Integrity safeguards

- **Database checks.** `postings` has `CHECK` constraints (`amount > 0`, `side IN ('DEBIT','CREDIT')`). Balance and "at least two postings" cannot be a plain check, so they are enforced in the service and re-verified by `ReportService.trial_balance` (the `check_books` tool in MCP), which re-reads every stored transaction and names any that fail.
- **Stable posting ids.** Editing a transaction updates postings in place where it can, so anything pointing at a posting keeps working.
- **Related entries.** `transactions.related_id` points at an earlier entry of the same person (a refund, a reversal, a cash-back…). It is only a link: nothing in the ledger, budget or reports reads it. The service refuses an id that is not the person's own, an entry related to itself and a circle; deleting the original clears the link; a backup carries it and a restore maps it to the new ids. The history snapshot carries `related_id`, and a deletion's snapshot also lists the entries that pointed at it (`related_from`), so restoring the entry links both ways again (`TransactionService._restorable_link`, `_relink`): the earlier entry must still exist, and an entry that has another link by now, or whose link would make a circle, is left alone.
- **References from outside.** `transactions.source` (a short kind such as `gmail` or `upi`, lower-cased), `external_id` (the reference that source gave the entry; it needs a source) and `source_url` (an http(s) link back) say where an entry came from. A partial unique index on `(user, source, external_id)` makes a source's reference belong to one entry; `TransactionService.create_once` answers a repeat with the entry already there when the date and rows are the same (the JSON API says 200 instead of 201, MCP says `already_recorded`) and refuses the same reference with different content. Changing an entry cannot take another entry's reference, deleting an entry frees its reference, and restoring a deleted entry gets it back unless it has been used since. The history snapshot, the backup (a file that repeats a pair is refused) and the details sheet carry them; nothing in balances, the budget or reports reads them.
- **Tags.** `tags` (`id`, `user_id`, `name` lower case up to 30 characters, unique per person) and `transaction_tags` (entry, tag, user; migration `a2c4e6f8b1d3`) make a tag its own thing on an entry; the note is plain words (before 2026-10-26 a tag was a `#word` in the note, `backend/finode/tags.py`, nothing stored). `backend/finode/tags.py` cleans names (`clean_name`: no `#`, lower case, letters, digits, `-`, `_`, at least one letter) and keeps `tags_in`, `without_tags` and `split_note` only to move the `#words` of older notes and backups into tags. An entry has up to 10 tags (`MAX_TAGS_PER_ENTRY`) and a person up to `FINODE_MAX_TAGS` (200). **A tag exists only while an entry carries it** (`TransactionRepository.set_tags` removes unused ones). `TransactionCreate.tags` / `TransactionUpdate.tags` (`None` keeps, `[]` clears) / `TransactionRead.tags`; lists load the tags of all rows with one query (`tag_map`); `list(tag=)` is a join. The history snapshot carries `tags`, so restoring an entry brings them back. Rename (into an existing tag it merges), merge and delete are `TransactionService.rename_tag` / `merge_tags` / `delete_tag`; they do not write the entries' history. The backup (version 3) carries each entry's `tags`; a file before version 3 has its notes' `#words` moved into tags on restore. The ledger export writes a `; tags: a, b` comment and the import reads it back; the CSV has a `tags` column.
- **Recurring entries are recorded once.** A unique index on `(recurring_id, recurring_date)` makes repeated or concurrent runs safe.

Any new code that writes transactions outside `TransactionService` must call the lock check itself, and any new write path should keep a test asserting `trial_balance().balanced`.

## Cash flow, not net worth (2026-11-22)

A **credit card** is a Liability and part of the budget like a Cash account. Since 2026-12-05 there are **Reserve** and **Loan** accounts again, outside the budget by their type: a SIP or an EMI is a transfer into one with a spending category on its line, money borrowed or redeemed comes out of one with an earning category (Borrowed, Redeemed), and `TransactionService._check_crossing` refuses an entry between the budget and one of them without it. Books kept before (Investments and Loans, groups of one's own, accounts outside the budget) were converted by `services/cash_flow.py`, which also converts an older backup as it is restored. Categories are their own table, apart from the Income and Expenses accounts the books keep (see [the budget](budget.md)).

Next: [The budget](budget.md).

- **Contacts (2026-11-06).** A contact (`contacts`, `contact_accounts`; migration `c8e0a2b4d6f3`) is a person, not an account. Making one makes two ledger accounts with it, "Due from X" (an asset: X owes you) and "Due to X" (a liability: you owe X), both outside the budget, so what is owed is always read from the ledger and never stored. The accounts follow the contact (renamed with it, never edited, closed, deleted or merged on their own). A contact nobody dealt with is deleted for good; one with entries is archived, and only once nothing is owed either way.
