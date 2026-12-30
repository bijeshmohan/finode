# Contacts: lending, borrowing, sharing a bill and settling up

Open **Settings › Your data › Contacts** (or **Contacts** in the sidebar on a wide screen). In the phone apps, tap **≡** at the top left, then **Contacts**. A contact is someone you lend to, borrow from or share costs with. Everything you do with them is kept on their page, and what they owe you (or you owe them) is always worked out from your books.

## Adding someone

**Add contact** asks for a name (up to 30 characters; two contacts can't share a name) and, if you like, a phone, email and note. Behind the scenes finode makes accounts named after them: *Assets › Cash › Contacts › Alice* (what Alice owes you) and *Liabilities › Credit › Contacts › Alice* (what you owe Alice), part of your budget, and the same under Reserve and Loan for what you keep outside it. They count in the totals on the Accounts page, on a line called **Contacts**, but you use them only through the contact's page.

## A contact's page

The big figure is what is owed: *Alice owes you ₹1,500.00*, or *You owe Alice*, or *All settled up*. Under it are four buttons: **Expense**, **Lend**, **Borrow** and **Settle** (Settle shows only while something is owed). They record nothing themselves: each one opens **+** (New transaction) with the contact already filled in, and you finish it there like any other entry.

- **Open** lists each amount still owed, oldest first, with how much of it has been paid back. Tap one to see the entry it came from.
- **Activity** lists everything you did together. Tap an entry to see it or **Reverse** it.

## Money that was already owed

If someone owed you (or you owed them) before you started with finode, fill in **Already owes you, or is owed?** on **Add contact**, or choose **Add an opening balance** in the **…** menu of someone already added. Say who owes whom, how much, and since when. It is added to your opening balances: none of your own accounts change, but what they owe you counts in Unallocated, and what you owe them is kept in Credit Dues, as with any opening balance. It can be paid back with **Settle** like anything else. To change it later, open it under **Activity** and tap **Edit**: you can change the amount, the day, the note and who owes whom. Once part of it has been paid back, the amount can't go below what was paid and who owes whom stays as it is.

## Lend, borrow and settle

All of it is a **Transfer** in **+** with a contact on one side and one of your accounts on the other (the **Lend**, **Borrow** and **Settle** buttons on a contact's page just open it for you). A contact on the **To** side is money going to them; on the **From** side is money coming from them. A line under the form says what it will do before you save:

- Money to someone you owe pays back what you owe them first. Money from someone who owes you does the same. Only what is left over is new: a loan (to them) or a borrowing (from them).
- With nothing owed that way, all of it is a loan or a borrowing.
- A loan or borrowing is **not** spending or income.

**Inside budget** is a switch on the form whenever a contact is on one side:

- **Off** is where **Lend** and **Borrow** on a contact's page start. What is owed is kept out of your budget. Money you lend from a bank account leaves the budget, so it comes out of Unallocated, or out of the **Envelope** you choose under the switch. Money you borrow, or are paid back, lands in Unallocated, or in the envelope you choose.
- **On** is where a transfer you start from **+** begins. The money moves between your account and the contact's, both in the budget, so Unallocated stays the same and there is no envelope to choose.

To move a loan you already recorded to the other side, open it in **Transactions**, tap **Edit** and turn the switch (not once something has been paid back). What is owed on each side is settled apart.

**Settle** fills in what is owed and puts the contact on the side that clears it. You can change the amount: paying less leaves the rest owed, paying more makes the extra a new borrowing or loan.

An entry you already recorded can become a loan too: open it, choose **Transfer**, and pick a contact on one side. It keeps its date, tags and related link. To turn a loan back into an ordinary entry, edit it and pick an ordinary account instead of the contact. Neither works once something has been paid back against it.

## A gift

A gift to or from a contact is an ordinary expense or income. Tap **+ Payee**, type **@** and choose the contact: the entry is saved in their **Activity** as a gift and nothing is owed. Type over the name, or tap the cross, to take them off again. It can be edited and deleted like any other entry.

## Share an expense or an income

**With**, on an expense or an income, says who shares it. It reads *Just me* until you choose contacts. In the phone apps you can add a new contact from the same list.

  - **Expense:** a bill you paid and share. Type the amount, choose the account you paid from (or several), then tap **With** and tick the contacts who share it. You are always in it. Choose **Equally**, **Amounts**, **%** or **Shares**; for the last three, a box next to each contact takes their amount, percentage or weight. Two lines at the bottom say your share, the only part your budget sees, and what the others owe you. Back on the page, the **With** rows say who owes what; tap one to change it. The categories and envelopes you choose cover only your share. If you had filled them in for the whole bill, finode scales them to your share and says so; take the contacts off again and your own amounts come back.
  - **Income:** money that came in, part of it not yours (rent you collect for a co-owner). Choose the category it is earned under and the account it was paid into, tap **Add contacts** to choose them, and type each contact's part in the box next to their name. Only the rest is your income; the parts you hold for contacts are money you owe them. If someone else received some of it for you, open **Someone else received some of it for you**: they now owe you that amount. A contact is on one side only.

A transfer has no With row of this kind: contacts are simply listed with your accounts on it (see above).

A shared bill or income can be changed later: open it, tap **Edit**, change it and save. It keeps its date, tags and related link. None of this works once a share has been paid back. **Expense** on a contact's page opens the same screen with that contact ticked.

## How a shared bill is worked out

The sheet divides the amount like this:

- **Equally**,
- **Amounts** (each contact's amount; they must add up to the total),
- **%** (they must make 100),
- **Shares** (weights: 2 and 1 means two thirds and one third).

The accounts you paid from must add up to the bill. Pennies that don't divide evenly go to the first people, so the shares always add up exactly.

The entry's page shows your share and, under **With**, who still owes you. **Category** and **Envelope** there split only your share: tap either one to change it.

If a friend paid the bill, record nothing that day. When you pay them back, record that as an ordinary expense.

## When you owe each other

Nobody is ever owed both ways. If you lend someone money while you owe them, or share a bill you paid with someone you owe, finode evens the two out at once: the smaller side is cleared in full and the same amount of the larger, oldest first. It shows in **Activity** as *Evened out*. None of your own accounts or budgets change, and it goes by itself if you reverse one of the entries it settled.

## Undoing

**Forgive** (in the **…** menu while something is owed) lets a debt go without any money moving. Forgiving what Alice owes you counts as spending in a category you choose (such as *Gifts given*); if Alice lets you off what you owe, it counts as earning in a category (such as *Gifts received*). You can forgive part of it; it clears the oldest amounts first and never more than is owed. It shows in **Activity** as *Forgiven* or *Let off*.

**Reverse** (in an entry's sheet) removes a loan, a shared expense, a settlement or a forgiven debt for good, as if it never happened. It can't be reversed while something has been paid back against it: reverse the payment first. Entries made this way can't be edited or deleted from Transactions; their sheet there points to the contact's page instead.

## Archiving and removing

From the **…** menu: **Archive** hides someone you're done with (only when nothing is owed either way; their history stays and you can restore them under the **Archived** chip). **Remove** deletes someone you never did anything with, and archives anyone else.

Assistants and the JSON API do all of this too (see the [API](../developer/api.md)).
