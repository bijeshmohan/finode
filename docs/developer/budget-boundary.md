# The budget boundary (planned, 2026-12-02)

**Status: agreed with the owner, being built (steps 1 to 6 done; step 6, contacts who use finode, was built in two parts: links and invites, then shared bills as proposals).** This page is the target. Until a step below is marked done, the code and the reference pages describe how finode works today, and their rules still hold. Each step updates its reference pages, `AGENTS.md` and [removed.md](reference/removed.md) when it lands.

The owner's aim: finode covers a person's finances broadly (budgeting, saving, net worth, investments, loans, money with people) while the budget stays simple. Someone who only adds budget accounts sees no change; someone who adds investments and loans gets more out of the app. The diagram from the brainstorm: <https://claude.ai/artifact/3GxVWSwTmokYUPsovxCL9S>.

## The model

### Four account types, each a parent account

| Type | Root | Budget | For example |
|---|---|---|---|
| **Cash** | Assets | inside | bank accounts, cash, wallets, FASTag, meal cards |
| **Credit** | Liabilities | inside | credit cards, buy now pay later, overdrafts |
| **Reserve** | Assets | outside | mutual funds, stocks, FDs, PPF, EPF, NPS, gold |
| **Loan** | Liabilities | outside | home, car and personal loans, card spend turned into an EMI |

> **Renamed (2026-12-05, the owner's choice):** the type first called Investment is called **Reserve**, since it also holds money set aside such as an emergency fund. Its key stays `assets.investment`; migration `b8d0f2a4c6e7` renames each person's parent account (`Assets:Investment` becomes `Assets:Reserve`), and imports and the assistant's `create_account` still accept the old name.

- These four replace today's Bank Account, Cash, Prepaid Wallet and Credit Card. Bank Account, Cash and Prepaid Wallet fold into Cash.
- Each type is a **parent account** under its root: `Assets › Cash › HDFC`, `Liabilities › Loan › Home loan`. The tree is root › parent › account, nothing deeper. A parent holds no entries of its own; its balance is the sum of the accounts under it.
- The person picks the type when they add an account. **The type never changes afterwards.** To change it, they open a new account and move the money across (as YNAB does).
- **The type decides the budget.** Cash and Credit are always inside, Reserve and Loan always outside. There is no separate in-budget choice, so no account ever moves across the boundary. (A per-account choice that could change over time was considered and dropped: moving an account carries its balance across the boundary and changes past budgets.)

### What crosses the boundary carries a category

Every entry is one of three kinds, judged by the accounts it touches:

- **Within the budget** (Cash ↔ Credit, Cash ↔ a contact): a transfer, **no category**. Paying the card bill is one.
- **Crossing the boundary**: money leaving the budget (to Expenses, a Reserve, a Loan) or entering it (from Income, a Reserve, a Loan). **It must carry a budget category** on the outside line: what it was spent on (Groceries, EMI, SIP) or where it came from (Salary, Borrowed, Redeemed). A refund takes the category it gives money back to. *Since 2026-12-15 (the owner's rule) the category may come later: left out, the line waits as Uncategorised on Budgets. An entry that crosses partly (a salary paid into the bank and EPF at once) carries one category on its Income or Expenses line, and the budget counts only the part that entered or left Cash and Credit (`reference/budget.md`).*
- **Outside the budget** (Reserve ↔ Loan, Loan → Expenses for interest, Income → Reserve for EPF): recorded, never counted by the budget. Budget income is take-home pay.

Income and Expenses stay the roots they are today, labelled by categories.

### Contacts

> **Since 2026-12-22 (the owner's choice)** a person has an account of each type, under that type's own Contacts: `Assets › Cash › Contacts › Ravi`, `Liabilities › Credit › Contacts › Ravi`, and the same under Reserve and Loan. The type decides the budget, as for any account, and they count in its total. The rules below hold; the places they name are the older ones. See `reference/people.md`.

- Each person has **two accounts**: `Assets › Contacts › Ravi` (Ravi owes you) and `Liabilities › Contacts › Ravi` (you owe Ravi). They replace "Due from Ravi" and "Due to Ravi". `Contacts` is a parent finode makes, not a type a person picks. On screen, say "Ravi owes you ₹200" or "You owe Ravi ₹200", not just "Ravi".
- **Contact accounts are inside the budget**, like Credit. When a friend pays ₹500 for your dinner, the entry is `Liabilities › Contacts › Ravi → Expenses` with the category Dining, counted on the day. (Until 2026-12-05 they were outside the budget and the spending was counted when you paid back.)
- **Settling up is a transfer** with no category. On a shared bill only your own share gets a category; the others' shares go to their contact accounts.
- **Evening out stays** (`services/people/netting.py`): only one of a person's two accounts ever has a balance. A single signed account per person was considered and declined: the owner prefers the plain asset and liability pair.
- **Forgiving a debt crosses the boundary** and needs a category: what Ravi lets you off is an inflow (e.g. Gifts received), what you let Ravi off is an outflow (e.g. Gifts given).
- **Inside and outside the budget (2026-12-08, the owner's choice):** a large loan to or from a person (to an uncle, from a brother) stays out of the budget. Each person now has `Assets › Contacts › Ravi › Inside` and `› Outside`, and the same under Liabilities. `Inside` is the old account (same id); `Outside` behaves like a Reserve or a Loan. Lending from Cash or Credit to Outside crosses the edge and carries a category (Lent; coming back, Repaid or Borrowed); from a Reserve or a Loan it takes none. Evening out happens on each side apart, never across. Shared bills and shared income stay inside. Details: `reference/people.md`.

### Net worth

Every account counts, inside the budget or not, **at what was paid**: assets minus liabilities, contacts included. Market value and revaluation are out of scope for now.

### Contacts who use finode

> **Put off on 2026-12-22 (the owner's choice, for the first release):** built, then taken out. The rules below are kept for when it returns; see `reference/removed.md`.

- A contact is always the owner's own private record, whether or not the person uses finode. Nobody's ledger depends on another user existing.
- Being on finode is an **optional link** between two contacts (one in each person's books), made only by invite and accept. No automatic matching by phone or email.
- A shared bill from a linked person arrives as a **proposal** that must be accepted. The receiver picks their own account and category. Nobody writes into another person's ledger.
- **Against spam:** only linked people can send proposals; declining is quiet; unlink and block on the contact's page; invites are capped per day and expire; nobody can look up whether a phone or email is on finode.
- **How an invite reaches someone (2026-12-05):** a one-time link the owner sends themselves (WhatsApp, SMS…). finode sends no mail or message, so it never says whether an address is on finode.
- Joining later: invite, accept, sync from then on; past history stays with each person. Deleting an account ends its links and cancels pending proposals; the other person's contact and history are untouched.

## Known limits

- A savings account is Cash, so an emergency fund in it must be budgeted to a category. Keeping it out of the budget means a Reserve (an FD or a liquid fund).
- A loan's balance drifts unless an EMI is split into principal and interest, or the balance is corrected to the lender's statement.
- A house, a car or jewellery has no type; net worth leaves it out.
- Investments stay at what was paid, so net worth shows no growth.

## Settled questions (2026-12-02)

- **Past budgets shift once.** When contacts move inside the budget, spending a friend paid moves from the month it was paid back to the month of the bill, for all history. No cutover date.
- **One Cash type** for bank accounts, cash and prepaid wallets. No sub-kind or separate icon.
- **Old backups stay as they are.** A backup of version 6 or older still turns investment and loan accounts into categories on restore (`services/data/cash_flow.py`).
- **Old paths stop working.** `Assets:HDFC` becomes `Assets:Cash:HDFC` with no period where both work; ids never change.

## Steps

One pull request each, to `develop`, in this order. Steps 1 to 5 can ship as one release; step 6 is its own project.

| Step | What | Status |
|---|---|---|
| 1 | Write the model down: this page, `decisions.md`, notes on the reference pages and `removed.md`, `AGENTS.md` | done |
| 2 | Account types as parent accounts: Cash and Credit (Bank Account and Prepaid Wallet folded into Cash), the parents, one level deeper, paths, pickers, backup, merge | done |
| 3 | Reserve and Loan outside the budget: their types and parents, `in_budget` by type, a category required on every crossing, creating them | done |
| 4 | Contacts inside the budget: rename and move under Contacts, count on the day, settling as a transfer, Forgive | done |
| 5 | Net worth: the figure, a view route, an assistant tool | done |
| 6 | Contacts who use finode: links, invites, proposals, anti-spam, security review | 6a (links and invites) done; 6b (shared bills as proposals) done; both taken out 2026-12-22, put off |

The gap between this page and `develop` as of 2 December 2026 (commit `63cd0bd`) is set out in the plan doc: <https://claude.ai/artifact/PVwytpX7nq28zCiX1ydrWW>.
