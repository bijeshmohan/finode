# The ledger

finode is a **double-entry** bookkeeping system. Every amount that moves is recorded as a transaction made of postings, and a transaction only exists if its debits equal its credits.

A person's ledger is kept in a **book** (`books`), one each for now: accounts and transactions belong to it, and the database refuses a posting whose transaction and account are in different books.

## Accounts are a tree

Each person has five system **root accounts**: `Assets`, `Liabilities`, `Equity`, `Income`, `Expenses`. They are created on first use (`AccountService._ensure_roots`) and cannot be renamed, moved or deleted. Every other account has a `parent_id`, and what it is (an asset, an expense…) is its root ancestor.

```mermaid
flowchart TD
    A[Assets] --> Cash["Cash (type)"]
    Cash --> HDFC["HDFC (account)"]
    Cash --> Wallet["Wallet (account)"]
    Cash --> People["Contacts"] --> Asha["Asha (what Asha owes you)"]
    A --> Reserve["Reserve (type)"] --> EPF["EPF (account)"]
    L[Liabilities] --> Credit["Credit (type)"] --> Card["Amex (account)"]
    L --> Loan["Loan (type)"] --> Home["Home loan (account)"]
    E["Expenses (waits to be categorised)"] --> Groceries["Groceries (category)"]
    I["Income (waits to be categorised)"] --> Salary["Salary (category)"]
    Eq[Equity] --> OB["Opening Balances (system)"]
```

**Assets and Liabilities** hold the accounts a person adds, each of a **type**: Cash and Reserve under Assets, Credit and Loan under Liabilities. finode makes one parent account for each type (`accounts.system_key`), which only holds accounts. Cash and Credit are part of the budget, Reserve and Loan are not. **Expenses and Income** hold the **categories**, each an account one level under its root with an icon and a colour (since 2026-12-20); a line on the root itself waits to be categorised, and reads as Uncategorised. **Equity** holds only Opening Balances.

The API keeps an older shape for categories: a line reads as the root plus a `category_id`, worked out from the account it is on (`CategoryRepository.present`), and a root line sent with a category is stored on the category (`CategoryRepository.target`).

Rules enforced by `AccountService`:

- **Root › type › account.** An account sits under its type's parent (`Assets › Cash › HDFC`), its type also a column (`accounts.type`), and holds no accounts; only a contact's sits one level deeper. Categories are one flat list per root.
- **Names** are trimmed, visible, on one line, at most 40 characters and cannot contain `:` (it is the path separator, as in `Assets:Cash:HDFC`). They are **unique under their root, capitals aside** (`_check_name_free`), because the paths name accounts in journal files and for assistants.
- **Dates** a person can enter lie between 1 Jan 1900 and 31 Dec 2999 (`clock.FIRST_DAY`, `LAST_DAY`, the `Day` type). Past the ends the month arithmetic could fail, so the edges are refused with a message rather than allowed to break pages.
- **Text** never holds a NUL character (Postgres cannot store it); it is dropped on every write.
- **No posting to a root** except `Expenses` and `Income`, which take what is not categorised yet, nor to a type's parent.
- **Types.** The person gives every account its type; finode never picks one (an untyped account in an import, a restore or the migration is refused, named).
- **No reclassifying.** An account keeps its type, because changing it would silently change what its history means.
- **Opening Balances** is a system account under Equity. Opening balances and direct balance edits are posted against it. It cannot be renamed, moved, deleted or given a balance directly.
- **Closing.** A closed account keeps its history but cannot be posted to. Closing is refused while it holds a balance. For a category the word is *Delete*: an unused one is removed for good, one with history is closed instead.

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

So buying groceries with cash is: debit `Expenses:Groceries`, credit `Assets:Cash:Wallet`, same amount.

`TransactionService._resolve` is where the invariants live: it checks that postings balance, that every account belongs to the person, that none is closed or a forbidden target, and the decimal places the currency allows. The per-person limits are checked beside it (`_check_limits`). The web form, the API, imports and the assistants all create transactions through this one service.

## Balances are derived

No balance is stored. An account's balance is computed from its postings (`AccountService._postings_by_account`, one query for every posting), counting entries dated **up to `as_of`**, which is today by default. Entries dated in the future therefore do not count yet, but the account's register still lists them (as "upcoming").

## Integrity safeguards

- **Database checks.** `postings` has `CHECK` constraints (`amount > 0`, `side IN ('DEBIT','CREDIT')`). Balance and "at least two postings" cannot be a plain check, so they are enforced in the service and re-verified by `ReportService.trial_balance` (the `check_books` tool in MCP), which re-reads every stored transaction and names any that fail.
- **Stable posting ids.** Editing a transaction updates postings in place where it can, so anything pointing at a posting keeps working.
- **Related entries.** `transactions.related_id` points at an earlier entry of the same person (a refund, a reversal, a cash-back…). It is only a link: nothing in the ledger, budget or reports reads it. The service refuses an id that is not the person's own, an entry related to itself and a circle; deleting the original clears the link; a backup carries it and a restore maps it to the new ids.
- **References from outside.** `transactions.source` (a short kind such as `gmail` or `upi`, lower-cased), `external_id` (the reference that source gave the entry; it needs a source) and `source_url` (an http(s) link back) say where an entry came from. A partial unique index on `(user_id, source, external_id)` makes a source's reference belong to one entry; `TransactionService.create_once` answers a repeat with the entry already there when the date and rows are the same (the JSON API says 200 instead of 201, MCP says `already_recorded`) and refuses the same reference with different content. Changing an entry cannot take another entry's reference, and deleting an entry frees its reference. The backup (a file that repeats a pair is refused) and the entry's page carry them; nothing in balances, the budget or reports reads them.
- **Tags.** `tags` (`id`, `user_id`, `name` lower case up to 30 characters, unique per person) and `transaction_tags` (entry, tag, user; migration `a2c4e6f8b1d3`) make a tag its own thing on an entry; the note is plain words (before 2026-10-26 a tag was a `#word` in the note). `backend/finode/tags.py` cleans names (`clean_name`: lower case letters, digits and single hyphens, a letter first, no hyphen last; a space becomes a hyphen) and keeps `tags_in` and `split_note` only to read the `#words` of older backups. An entry has up to 10 tags (`MAX_TAGS_PER_ENTRY`) and a person up to `FINODE_MAX_TAGS` (200). **A tag exists only while an entry carries it** (`TransactionRepository.set_tags` removes unused ones). `TransactionCreate.tags` / `TransactionUpdate.tags` (`None` keeps, `[]` clears) / `TransactionRead.tags`; lists load the tags of all rows with one query (`tag_map`); `list(tag=)` is a join. Rename (into an existing tag it merges), merge and delete are `TransactionService.rename_tag` / `merge_tags` / `delete_tag`. The backup (since version 3) carries each entry's `tags`; a file before version 3 has its notes' `#words` moved into tags on restore. The ledger export writes a `; tags: a, b` comment and the import reads it back; the CSV has a `tags` column.

- **The budget follows.** An entry's move in the budget's ledger is written, changed and deleted with it (`TransactionRepository`), and `check_books` also names any entry the envelopes do not follow.

Any new write path keeps a test asserting `trial_balance().balanced`.

## Contacts

A contact (`contacts`) is someone the person shares bills with, lends to or borrows from: a record, not an account. Making one makes an account of each type with it, under that type's own `Contacts` (`accounts.contact_id`): `Assets › Cash › Contacts › Asha` is what Asha owes, `Liabilities › Credit › Contacts › Asha` what Asha is owed, and the same under Reserve and Loan for a large loan kept outside the budget. So what is owed is always read from the ledger, never stored. The accounts follow the contact: they are renamed with it, never edited, closed, deleted or merged on their own, and only the contacts' services post to them (`TransactionService(contacts=True)`). A contact nobody dealt with is deleted for good; one with entries is archived, and only once nothing is owed either way. More in [the contacts reference](../developer/reference/contacts.md).

## Files from before

A journal or a backup may come from an older finode. `services/data/cash_flow.py` and `services/data/flatten.py` turn what it holds (groups of accounts, subcategories, accounts of older types) into today's shape as it is read. An account with no type is refused and named: finode never picks one.

Next: [The budget](budget.md).
