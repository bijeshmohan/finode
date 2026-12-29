# Accounts and categories

## The idea

Money is always *somewhere* and always *for something*. finode keeps both as accounts in one tree:

- **Accounts** are where money is, and each is one of four kinds: **Cash** (a bank account, cash in hand, or a prepaid wallet such as a meal card, FASTag, a gift card or an app wallet), **Credit** (a credit card), **Reserve** (a fund, shares, a deposit, EPF) or **Loan** (a home, car or personal loan). finode keeps one more by itself, *Opening Balances*, for what you had when you started.
- **Categories** are what money is for: Expenses (Food, Rent) and Income (Salary).

Every transaction moves an amount *from* one place *to* another, and the books stay balanced because both sides are recorded. You never have to think about debits and credits to use it.

## Your budget and your net worth

finode follows your **cash flow**: what came in, what went out and where you stand. The **Accounts** page leads with your **net worth**: everything you own less everything you owe, investments, loans and what contacts owe you included, at what you paid (finode does not look up today's prices). Tap the small arrow beside it to see the sum. Under it is the same figure in two parts: **Budget** (your Cash accounts less what you owe on Credit) and **Savings and loans** (Reserve less Loan). Every account is one of four types, and the type decides whether it is in the budget: **Cash** (bank accounts, cash, wallets) and **Credit** (credit cards) are; **Reserve** (funds, shares, deposits, EPF) and **Loan** (a home, car or personal loan) are not. What contacts owe you, and what you owe them (see Contacts), counts in these too: a type's total includes it, on a line called **Contacts** that opens the Contacts page. There is nothing to switch on, and an account keeps its type for good.

Money that moves between the budget and a Reserve or a Loan is a **transfer** and needs no category. A SIP or an EMI from your bank leaves the budget, so you can say which **envelope** it comes out of, such as *Investing* or *EMI*; money coming back, such as a fund you sold or a loan paid into your bank, lands in Unallocated. A move between two accounts outside the budget is never seen by the budget. (You don't have to add investments or loans at all: a SIP or an EMI can still be plain spending in a category.)

## Accounts page

**Accounts** is one page: your net worth in a card, then the kinds, each with a heading (its icon, its name, and its total at the right) over a **list** of its accounts. A row is the account's name and its balance, nothing else; a card's bill is on the card's own page. Balances have no sign, whether you hold the money or owe it: a minus shows only when an account is below zero. The kinds come in your order (**Settings › Order of account types**; it starts Cash, Credit, Reserve, Loan). When contacts owe you, or you owe them, a last row, **Contacts**, says how much. **All transactions**, under the net worth on the web, opens the full list. Before you have an account the page shows the four kinds instead, each with what it is for: tap one to add your first. Things to know:

- Every open account is listed, used or not. Closed ones are tucked behind one **Load more** button at the bottom (they carry a *closed* badge).
- An account belongs to its kind for good, and holds no accounts of its own.

### Add an account

Tap **Add account** after the last list (in the phone apps, the **+** at the top). The form asks for a **Name**, the **Kind** (Cash, Credit, Reserve or Loan; you choose one), an optional **Current balance** (**Amount you owe now** for a credit card or a loan) and an optional note (behind *+ Add a note*). The balance is recorded as an *Opening balance* entry against the system's Opening Balances account, and you will see it in your transactions.

<img src="img/accounts.png" alt="The Accounts page: net worth, then a list of accounts under each kind" width="300">

An account page shows its balance (the **+** at the bottom adds an entry for this account), a small **i** beside the name when you wrote a description for the account (tap it to read the note), a **…** menu (Edit, close it), and its transactions (the newest first; older ones load as you scroll down). Entries dated in the future are in one **upcoming** card at the top of that list.

Each kind has its own icon, shown on its heading and when you choose a kind for a new account: a banknote for Cash, a card for Credit, a rising line for Reserve and a building for Loan. Cash and Credit are in blue, since they are your budget; Reserve and Loan are in grey. A transfer between your accounts shows the icon of the account the money went into (paying your card bill shows the card). Each kind is also an account of its own that holds yours: an account sits under its kind (as `Assets:Cash:HDFC` in an export), and the kind's total is the sum of its accounts. You cannot rename, close or record an entry on a kind itself.

<img src="img/account-page.png" alt="An account page: the month, the balance with money in and out, its last six months as bars, and the month's transactions" width="300">

### Colours and signs on an account's page

- **Green with a `+`** is money coming into the account, or a **payment into a card** (it lowers what you owe).
- Money going out, a **charge on a card** included, has a `−` in the ordinary colour, not red.

### Credit cards

A credit card's balance is what you owe. A purchase on it is spending the day you swipe; paying the bill is a *transfer* from your bank account to the card.

### A month of an account

An account's page shows **one month at a time** (a credit card with its bill days shows a billing cycle instead). The line under its name says which (November; the year shows for another year). The card shows the **balance** (today's for this month, the month's last day for a past one), what it started the month at, and the **money in** and **money out** that month, transfers between your own accounts included. For a loan it is what was **added** and what you **repaid**. The list below holds only that month's transactions. The **bars** are its last six months, each as tall as the balance at its end (for a card, each bill): tap one to go to that month, swipe them sideways to see older ones, back to your first entry. There are always six: a month before your first entry is a tiny empty bar. A category's page and an envelope's page work the same way, with what each month spent (or earned).

### A card's bill

Give a credit card its **statement day** (the day of the month the bank closes the bill) and its **payment due day** when you add or edit it (31 means the last day of a shorter month; a due day earlier in the month than the statement day falls in the next month). Its page then shows **one billing cycle at a time**: the cycle's dates are on the line under its name (16 Nov – Today for the cycle still running, 16 Oct – 15 Nov for a past one), and the bars are its bills: tap one to see that cycle; the figure and the list below follow it. It opens on the cycle still running: what you have spent in it so far and what you owe in all, and, while the last statement is unpaid, its bill with the due date (in amber when it is near, in red when it is overdue) and **Pay** beside it. Choose the cycle before to see the last statement: what it billed, what was spent and paid in that cycle, what you paid since and what is left to pay ("nothing left to pay" once it is covered). Older statements say when they were due. The bill is what you owed when the latest statement closed, less the payments and refunds since. **Pay** opens the Add screen with the card as the account paid and the bill as the amount; you choose which account it comes from, and you can change the amount to pay a part. Nothing is stored for the bill: it is worked out from your entries, so it follows any change you make to them. A bill that is due within 5 days, or overdue, and not paid also appears under the **bell** ("Visa bill is due in 2 days", with **Pay bill**) and goes from it as soon as it is paid. The bank's own figure may differ from yours (a late posting, a fee): finode works the bill out from your entries. Two things bring it closer. A card that posts a line later than its date (see *The date a card posts a line* under Transactions) counts that line in the later statement. A card that rounds its bill can say how in **Round the bill** on its form (to the nearest rupee, or up to the next one): the bill then shows the rounded figure, and the last statement says how much was rounded, and paying that amount settles it; the few paise left over carry into the next statement.

### Closing and deleting

An account that holds a balance cannot be closed. A closed account keeps its history but disappears from pickers; **Reopen** it any time. Closing is in the account's **…** menu. An unused account can be deleted for good. A closed account is listed under **Load more** on the Accounts page; open it to **Reopen**. Deleting is for good.

## Categories page

**Categories** lists what your money is for, by name: your **Income** categories (Salary, Interest) or your **Expense** categories (Groceries, Rent), one kind at a time, with a switch between them. Envelopes are something else: the money you set aside, kept on the Envelopes page ([Budgeting](budgeting.md)), and a category never picks one. A category is a name, an icon and a colour, and each row shows just that. The **+** at the top adds one (on the web, the line after the list). Tap a category to open its own page: what it came to in a month and that month's transactions (tap a bar to see another). Its **…** menu has **Edit** (change the name, icon or colour) and **Delete** (it asks first).

<img src="img/categories.png" alt="The Categories page: the switch between Income and Expense, and the categories by name" width="300">

To add one, give it a name and choose its **icon** (tap *Choose an icon* and pick one from the groups: food and home, getting around, health and family, fun and shopping, money; about a hundred in all); every category has one, and it shows beside the category on Categories, the Add screen and your transactions. Categories you had before icons came show a plain tag until you open one, tap **Edit** and choose. Categories are one flat list: a category holds no other categories.

**Deleting a category:** open it, then **…** and **Delete**. If it has never been used it is removed. If it has history it is *closed* instead: it leaves your lists and pickers but stays in your history and reports. Open it from one of its old entries and **Restore category**, under the **…** menu on its page, brings it back.

## Notes

Names can be up to 40 characters, must be visible and on one line, cannot contain a colon (`:`), and must differ from the other accounts or categories in the same place (capitals do not count: `Food` and `food` are the same). Dates you can enter run from 1900 to 2999.
