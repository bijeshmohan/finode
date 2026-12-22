# Using finode from an AI assistant

finode has an **MCP server**, so an assistant such as Claude can read your books and, if you allow it, record things for you. You stay in control: you choose the access level for each connection, can change it at any time, and can disconnect.

## What an assistant can do

**Read** (always available on a connection):

| Tool | Answers |
|---|---|
| `get_status` | what this connection may do, today's date, how much room is left today, when your books last changed |
| `list_tags` | your tags (`reimbursable`, `goa-trip`) and how often they are used; search finds entries by tag |
| `get_card_bill` | a card's bill from its statement day and due day: what is due, by when, and what was spent since |
| `check_balance` | compares a bank or card statement's balance with your books on the same day and points at the entry that could explain a gap |
| `payee_defaults` | which accounts you usually use for a payee, so an assistant books it the way you do |
| `get_net_worth` | your net worth (on a day, today by default): everything you own less everything you owe, investments, loans and people included, at what you paid, with the sum behind it |
| `get_overview` | your cash on hand (bank, cash and wallets less what you owe on cards), this month's money in and out, your currency |
| `list_accounts`, `get_account` | your accounts (with their ids, their kind: Cash, Credit, Reserve or Loan, and what they are for) and one account's balance and recent activity |
| `search_transactions`, `get_transaction` | find and open entries; a search also counts and totals everything it matched |
| `spending_breakdown` | where the money went, by category |
| `list_categories` | your categories (spending ones are budgeted, earning ones label income), with their paths |
| `get_envelopes` | your envelopes: what is in each, the short ones, and Unallocated |
| `get_envelope` | one envelope and its register: fills, moves and spending, with the balance after each |
| `list_recurring` | your recurring rules |
| `check_books` | re-checks that every transaction balances and that your envelopes agree with your accounts |

**Write** (only on a read & write connection): `record_transaction`, `record_split`, `record_transactions` (an EMI or a SIP is spending in a category such as `EMI`; a row of a split may name only a category; up to 50 entries at once, all saved or none, safe to send again when each has a source and reference), `update_transaction`, `delete_transaction`, `create_account`, `create_category`, `create_recurring`, `stop_recurring`, `resume_recurring`, `skip_recurring_occurrence`, `fill_envelope`, `move_envelope_money`. Recording or changing a transaction can link it to an earlier one (`related_to`, for a refund or reversal) and put **tags** on it (`tags`, a list; `update_transaction` also takes `add_tags` and `remove_tags`; `create_recurring` takes `tags` too, which every entry the rule records gets). A `#word` written in a note is only text: the reply says so (`notice`) when an assistant does it. They also take `source`, `external_id` and `source_url` for an entry that comes from outside finode (a bank message, a mail): sending the same source and reference again returns the entry already made instead of a copy, and `search_transactions` finds an entry by them. `record_transaction`, `record_split`, `record_transactions`, `update_transaction` and `delete_transaction` also take `dry_run`: finode checks every rule and tells the assistant what would be saved without saving anything, which works on a read-only connection too, so an assistant can show you a change before you allow it.

There is also a ready-made prompt, `monthly_review`, which asks the assistant for a short review of a month.

**Account and tag tools** (only on a *read, write & manage accounts* connection): `rename_tag` (fix a spelling on every entry; into an existing tag it merges), `merge_tags` and `delete_tag` (the entries stay), and `update_account` (rename, change the note, move under another account, budget settings), `close_account`, `reopen_account` and `merge_accounts`, and the same for categories: `update_category` (rename, note, move into another group), `close_category`, `reopen_category` and `merge_categories` (fold one category into another, e.g. two that mean the same: its entries, budget amounts and recurring rules move to the other and it goes; the assistant should show you a preview first, and it cannot be undone). An account's id never changes when it is renamed or moved, so an assistant that remembers the id keeps working.

What it **cannot** do: delete accounts (other than folding one into another with a merge), change settings, make tokens, or reach another person's data. There are three access levels: **read only**, **read & write** (transactions and the budget; it can add accounts and categories but not change them) and **read, write & manage accounts** (also rename, move, close, reopen and merge accounts and categories, and rename, merge or delete tags; it never deletes an account or a category outright). A tool a connection may not use is listed but refuses, and the assistant tells you which level to allow. Account changes reorganise your whole history, so the last level is for assistants you trust; an entry a merge moves records the assistant's name.

Anything an assistant records is marked on the transaction ("Added by Claude" in blue), and the entry's details sheet says who added it and who last changed it (the edit page says nothing about it).

You can refer to accounts by their path (`Assets:Bank:HDFC`) or by a unique end (`HDFC`). Amounts are in your currency, as plain numbers.

## Connecting

Open **Profile › AI assistants**. There are two ways.

### A. Connect by signing in (Claude on the web or your phone)

1. In the app that offers custom connectors (for example Claude), add a connector using the address shown under *Connect by signing in*. Use the Copy button.
2. You are sent to finode (sign in if asked) and see a consent page: choose **read only**, **read & write** or **read, write & manage accounts**.
3. Done. The connection is listed under *Connected*.

### B. Connect with a token (Claude Code, Claude Desktop, Cursor, …)

1. Under *Connect with a token*, give it a **name** (where you will use it; it shows next to everything the assistant records) and choose the access level.
2. **Create token.** A box titled *<name> is ready* shows the secret once, with a **Copy token** button; copy it now, because finode keeps only a fingerprint and cannot show it again. The secret starts with `fin_`.
3. Use the setup instructions on the page. For Claude Code, for example:

   ```bash
   claude mcp add --transport http finode <the address on the page> --header "Authorization: Bearer <your token>"
   ```

   Other clients take the address and an `Authorization: Bearer …` header; the page shows ready-made snippets.

## Changing or removing access

On the same page every connection has **Allow changes** / **Make read only** / **Allow account changes** / **Stop account changes**, and a way to **disconnect** or revoke it. A revoked token stops working immediately. Disconnecting an app also revokes its sign-in with Supabase.

## Tips

- Start with a **read only** connection and ask questions ("what did I spend on food last month?", "how much is left in my envelopes?").
- Before letting an assistant record anything, ask it to tell you what it is going to record. Deleting a transaction is for good (finode keeps no history), so assistants are told to ask you first.
- Your data is only reachable with a valid token or approved connection, and a token works **only** on the assistant endpoint, never on the website or the JSON API.
