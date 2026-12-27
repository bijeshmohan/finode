# Settings and your data

## Settings

Settings is about how the application works (your name and your data are on Profile).

| Setting | What it does |
|---|---|
| **Preferences › Currency** | the one currency of your ledger. Changing it relabels; nothing is converted |
| **Preferences › Appearance** | match the device, light or dark (kept per browser) |
| **Your data** | backup, export and import, **Tags** and **AI assistants** (connect Claude or another assistant, see [the MCP guide](mcp.md)) |
| **About** | *Send feedback* (when the installation has an address for it), *Help* and the *Privacy policy*, *About this test*, and *Sign out* (the red row at the end) |

## Profile and your data

There is no separate Profile page: the header of Settings is you (tap it to change your name), and the same page holds **AI assistants** (see [the MCP guide](mcp.md)), **Your data** and sign out.

### Your data

- **Export**: a plain-text ledger file (readable by ledger and hledger) or a CSV for spreadsheets. Always available.
- **Import**: bring in a ledger file. Only possible while you have **no transactions** yet. You see a preview first, and it is all-or-nothing. Anything finode cannot represent (another currency, prices, conversions) is refused with the line number.
- **Full backup**: one JSON file with everything you recorded (settings, accounts, transactions, budget plan). **Restore** puts it back, but only into an empty ledger. Recurring transactions in a backup made before 22 December 2026 are left out: finode no longer keeps them. Access tokens and connected apps are not included; set those up again.
- **Erase my books**: removes every account, transaction and budget but keeps your profile, tokens and connections. You type your email to confirm.
- **Delete my account**: removes everything including your sign-in (offered only when the installation allows it).

### On a phone without an account

The phone apps keep your books on the phone. **Settings › Back up** saves them as a file, which you can keep in iCloud Drive, Google Drive or anywhere else; **Restore a backup** reads it into empty books. The phone's own backup (iCloud or Google) holds your books too, when it is turned on.

**Settings › Sync** puts the same books on your other phones and on the web. If your account already has other books, finode asks which to keep and saves the others as a backup file first. **Turn off sync** keeps your books on the phone and in your account; from then on they are apart. Import, AI assistants and deleting your account need sync.

Keep a backup file safe from time to time, especially before experiments.

## If you are running finode yourself

Nightly database dumps, deployment and configuration are described in [Data and operations](../architecture/data-and-ops.md).
