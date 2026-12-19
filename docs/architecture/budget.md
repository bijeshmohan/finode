# The budget

finode uses **envelope budgeting** (the YNAB idea): every unit of money in your budget accounts gets a job. The budget sits **on top of the ledger without changing it**.

Since 2026-12-19 it is **classic envelopes** ([envelopes](../developer/envelopes.md)): each spending category is an envelope whose balance carries forward, filled and moved by dated moves (`envelope_moves`, `services/envelope.py`); what is in no envelope is Unallocated. The monthly plan described below (`budget_allocations`) became fills on the 1st of each month and is gone; `services/budget.py` (`BudgetService`) now reads a month through the envelopes, for Home and a category's page.

## What is stored, and what is not

Only these things are stored:

| Stored | Where |
|---|---|
| Fills and moves: money put into an envelope, moved between two, or taken back, each on its day | `envelope_moves` (user, date, from and to category, either empty for Unallocated, amount, note) |
| Which accounts are part of the budget | nothing: the type decides, Cash and Credit in, Reserve and Loan out (`account_types.in_budget`) |

Everything else is **derived on demand** from postings and the plan, so editing a transaction can never leave the budget stale.

## The four numbers

For a month and an expense category:

- **Assigned** — what you gave the category this month.
- **Activity** — postings to the category in transactions that touch a budget account. An entry that touches no budget account (only a person's accounts) is not the budget's business.
- **Available** — what you can still spend:
  `max(0, last month's available) + assigned − activity`
- **Ready to assign** — money in budget accounts that has no job yet:
  `ready to assign = money in accounts − reserved for cards − Σ available − assigned to later months`


`BudgetRead` always satisfies that sum, and the page and the `get_budget` tool show it.

```mermaid
flowchart LR
    CASH["Money in budget accounts<br/>(debits − credits, to month end)"] --> RTA
    CARDS["Owed on budget credit cards"] -->|subtract| RTA
    AV["Σ available of every category"] -->|subtract| RTA
    LATER["Assigned to later months"] -->|subtract| RTA
    RTA(["Ready to assign"])
```

### Rolling month to month

`BudgetService._roll` carries the figures forward:

- Leftover money **carries into the next month**.
- An **overspent** category (negative at the end of a month) starts the next month at **zero**, and the deficit is taken out of *Ready to assign* from then on. In its own month an overspent category just shows negative and Ready to assign is unchanged. `overspent_last_month` reports what was deducted.
- Budgeting **starts with the first month anything was assigned**. Earlier spending is ignored, because cash is the balance *now* and past spending already left it; counting it would deduct it twice.
- Money assigned to **later months** is subtracted from Ready to assign in every earlier month, so assigning ahead uses up what is ready now, and the same money reads the same from either month.
- **Moving money** between categories (`move`, limited to what is available) never changes Ready to assign.
- A month's **assigned amount may be negative** to take back what an earlier month left in the category (Move money writes the same), but not by more than the category has left. Otherwise the category would show as overspent with nothing spent and Ready to assign would exceed the money there is.

## What Budgets is not

The Budgets page (then Plans) was once three sections, Spend, Build (money moved into funds and loans paid down) and Earn (expected income). Build and Earn were removed on 2026-10-22: moving money between accounts does not change net worth, only income does, and the envelopes already covered the rest. Migration `c4e6a8b0d2f4` dropped `accounts.saving` and the profile's section switches and deleted the plan rows of funds, loans and income accounts (the ledger was not touched). A fund or loan payment is budgeted as spending through the **category on its line** (nothing is filled in for the person). Savings goals (their own `goals` and `goal_allocations` tables and a **Goals** chip) came after and were removed on 2026-11-05; the identity is now `ready_to_assign = money_in_accounts − reserved_for_cards − Σ available − assigned to later months`.

## Budget accounts (2026-11-22)

| Kind of account | Effect |
|---|---|
| Cash (bank accounts, cash, wallets) | Its balance is the cash you can assign. |
| Credit | Purchases count as category spending the day they are made; the debt is subtracted from cash and shown under **Cards to pay**. |
| Reserve, Loan | Outside the budget. Money into one from Cash or Credit is spending in the category on its line (SIP, EMI); money out of one into Cash or Credit is income in its earning category (Redeemed, Borrowed). Moves between them are not counted. |

Cash and Credit are the budget; Reserve and Loan are tracked beside it (since 2026-12-05), and every entry that crosses between the two carries a category on the outside line, or it is refused. There is no net worth yet. Reports: the breakdown, the Categories page and the overview's `spent` and `expenses` are the same money, by category; the overview's `cash_on_hand` replaces net worth.

Credit cards need no assigning. The collapsible credit-accounts row on Home shows what is owed at the month's end (`BudgetCard.owed`), with the month's charged and paid; it is the same arithmetic, made visible.

## Groups

Categories are one flat list (since 2026-11-23): every row's figures are the category's own; there are no group totals or group budgets. The page shows no separate row for it.

## Targets and notes (removed)

Budget targets (monthly, weekly, refill, by-date and yearly wishes per category, "Assign what is needed", the week-by-week view) and a category's short note on the budget were taken out on 2026-10-24: nobody used them. Migration `f2c4e6a8b0d1` drops `budget_targets`; the API's target routes, the web target page and the assistants' `set_budget_target` and `fund_budget_targets` went with them. Older backups that carry `targets` are read and the targets ignored.

## Setting up a month

`copy_previous` assigns each open category what it got last month, only where nothing is assigned yet. `assign` and `move` refuse a month that ends inside the locked period.

## Where it surfaces

- **Apps:** Envelopes (Unallocated, Fill envelopes, the short ones with Cover) and one envelope's page with its register.
- **Home:** one number, *Left in envelopes* (the envelopes above zero; short ones show under Watch).
- **API:** `/api/envelopes`, `/api/views/envelopes`, `/api/views/envelope/{category_id}`; `GET /api/budget/` reads a month.
- **MCP:** `get_envelopes`, `get_envelope`, `fill_envelope`, `move_envelope_money`.

Next: [The app](web-ui.md).

## Categories apart from the books (2026-10-29)

The plan is kept against **budget categories** (`budget_categories`: spending or earning, two levels), not against Expenses accounts. A category is a label on the lines of a transaction (`postings.category_id`); the budget's activity is the lines that carry a spending category in entries that touch a budget account, where the line's own account is not part of the budget. The books are pure: an expense debits the root Expenses account and an income credits Income, and the line itself carries the category, so there is no account behind a category. A payment into a loan or fund carries the category it was labelled with, which is how an EMI or a SIP is budgeted without an account made up for it. A payment saved without a category is listed in the bell's To do sheet. The identity `ready_to_assign = money_in_accounts − reserved_for_cards − Σ available − assigned to later months` is unchanged.
