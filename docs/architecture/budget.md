# The budget

finode uses **classic envelope budgeting** ([how the budget works](../developer/reference/budget.md#how-the-budget-works), since 2026-12-19): an envelope is a part of your money set aside for something, kept in a ledger of the budget's own, whose balance carries forward. You fill envelopes from **Unallocated** (the money in your budget accounts that is in no envelope yet), move money between them, and spend from them. The budget sits **on top of the ledger without changing it**.

## What is stored, and what is not

The budget is a small ledger in the same book as the accounts (since 2026-12-22):

| Stored | Where |
|---|---|
| The envelopes, with finode's own in every book: Unallocated and Credit Dues (shown), Inflow and Outflow (never shown) | `envelopes` |
| Every movement of money between envelopes on a day: a fill, a move, a take-back, or what an entry took out of or brought into the budget (then it names the entry) | `moves` |
| What a movement did to each envelope, adding up to zero | `legs` |
| Which accounts are part of the budget | nothing: the type decides, Cash and Credit in, Reserve and Loan out (`account_types.in_budget`) |

Balances are **derived on demand** from the legs, never stored. An entry's move is saved, changed and deleted together with the entry, so editing a transaction never leaves the budget stale; `check_books` and every test re-check that the two ledgers agree.

## The numbers

`services/budget/envelope.py` (`EnvelopeService`), counted to today (or any day):

- **Cash**: money in the budget's accounts (Cash less what is owed on Credit, contacts' accounts under them included).
- **An envelope's balance**: every fill and move into it, less moves out and take-backs, less what was spent from it, since budgeting started. Below zero it is **short**, and it stays short until money is moved in: there is no monthly reset.
- **In envelopes**: all the balances together, short ones counting below zero, with what Credit Dues holds above what is owed (below zero when money was moved out of it).
- **Unallocated**: its own envelope's balance, always equal to cash − in envelopes, cash being Cash accounts less what is owed on Credit.
- **Credit Dues**: money kept for what is owed on Credit accounts; short, like any envelope, once money is moved out of it. Unallocated + in envelopes + what is owed = the Cash accounts.

```mermaid
flowchart LR
    CASH["Money in budget accounts<br/>(Cash and contacts, less Credit owed)"] --> UN
    ENV["Σ envelope balances<br/>(fills − spending)"] -->|subtract| UN
    UN(["Unallocated"])
```

- **Moving money** between envelopes never changes Unallocated; taking more than an envelope holds needs a yes (`allow_short`).
- Spending **in no envelope** comes out of Unallocated, and the entry waits under **To sort** until it is filed. Spending from before the first fill came out of Unallocated too, but is not asked about.

`services/budget/budget.py` (`BudgetService`) reads one month through the envelopes for `/api/views/home` (the phones' widgets): what was put into each envelope that month (*assigned*), spent from it (*activity*) and is in it at the month's end (*available*).

## Budget accounts

| Kind of account | Effect |
|---|---|
| Cash (bank accounts, cash, wallets) | Its balance is money for the envelopes. |
| Credit | Purchases are spending from an envelope the day they are made; the money goes to Credit Dues until the bill is paid. Card overspending works as cash does. |
| Reserve, Loan | Outside the budget. Money into one from Cash or Credit (a SIP, an EMI) leaves the budget: it comes out of the envelopes the entry names, or Unallocated. Money out of one into Cash or Credit (redeemed, borrowed) comes into Unallocated. Moves between them are not counted. |

Such an entry is a transfer and needs no category; its envelopes tell the budget. An entry with Expenses/Income lines and Reserve or Loan lines too counts only the share that entered or left Cash and Credit.

## Categories have no part in it

A category says what money was for; an envelope is where it was set aside. They are two unrelated things (the owner's rule, 2026-12-19): a category never picks an envelope, and an entry may have either, both or neither. A category is an account one level under Expenses or Income ([the ledger](ledger.md)); an envelope is a row of its own table, never an account. An entry whose money leaves the budget splits that outflow across envelopes by amount, checked in one place, `services/ledger/envelope_split.py`.

## What the budget is not

- **No monthly plan** (removed 2026-12-19): assigning a month, Move money, Copy last month's amounts, Ready to assign with its reset of overspending, and assigning ahead went with classic envelopes; the plan's rows became fills on the 1st of each month (migration `a8c0e2f4b6d9`).
- **No Build and Earn sections** (removed 2026-10-22): moving money between accounts does not change net worth, only income does.
- **No savings goals** (removed 2026-11-05), **no targets or notes** (removed 2026-10-24), **no groups** of categories (removed 2026-11-23).

## Where it surfaces

- **Apps:** Envelopes (what needs you on top: Unallocated with Fill, the short ones with Cover, entries to sort; then every envelope) and one envelope's page with its register.
- **The phones' widgets:** one number, *Left in envelopes* (the envelopes above zero; short ones show under Watch).
- **API:** `POST /api/envelopes/moves`, `POST /api/envelopes/fill`, `/api/views/envelopes`, `/api/views/envelope/{envelope_id}`; `PUT` on an entry's envelopes ([the routes](../developer/api.md)).
- **MCP:** `get_envelopes`, `get_envelope`, `create_envelope`, `fill_envelope`, `move_envelope_money`, `set_envelope_split`, `update_envelope`, `merge_envelopes`.

Next: [The app](web-ui.md).
