# Settings and your data

## Settings

Everything about you and how finode works is on this one page. Its first row is you: tap it to change your name.

| Setting | What it does |
|---|---|
| **Signing in › Two-step sign-in** | off unless you turn it on: after your password, finode asks for a code from an authenticator app (Apple Passwords, Google Authenticator and the like). Turning it on signs your other devices out. Keep the app when you change phones: without it, only the person who runs finode can let you in |
| **Signing in › Sign out** | this browser |
| **Signing in › Sign out other devices** | for a lost phone: every other phone and browser, within the hour. Books on a phone stay there; an assistant that signed in has to be connected again |
| **Preferences › Currency** | the one currency of your ledger. Changing it relabels; nothing is converted |
| **Preferences › Appearance** | match the device, light or dark (kept per browser) |
| **Preferences › Order of account types** | the order in which Cash, Credit, Reserve and Loan are listed |
| **Your data** | *Backup, export and import*, *Contacts*, **AI assistants** (connect Claude or another assistant, see [the MCP guide](mcp.md)) and *Send crash reports* (off unless you turn it on) |
| **About** | *Send feedback* (when the installation has an address for it), *Help*, the *Privacy policy* and, during a test, *About this test* |

## Your data

**Settings › Backup, export and import** has:

- **Export**: a plain-text ledger file (readable by ledger and hledger) or a CSV for spreadsheets. Always available.
- **Import**: bring in a ledger file. Only possible while you have **no transactions** yet. You see a preview first, and it is all-or-nothing. Anything finode cannot represent (another currency, prices, conversions) is refused with the line number.
- **Full backup**: one JSON file with everything you recorded (settings, accounts, categories, transactions, envelopes, contacts). **Restore** puts it back, but only into an empty ledger. Recurring transactions in a backup made before 22 December 2026 are left out: finode no longer keeps them. Access tokens and connected apps are not included; set those up again.
- **Erase my books**: removes every account, transaction, category, envelope and contact but keeps your profile, tokens and connections. You type your email to confirm.
- **Delete my account**: removes everything including your sign-in (offered only when the installation allows it).

### On a phone without an account

The phone apps keep your books on the phone. **Settings › Back up** saves them as a file, which you can keep in iCloud Drive, Google Drive or anywhere else; **Restore a backup** reads it into empty books. The phone's own backup (iCloud or Google) holds your books too, when it is turned on.

**Settings › Sync** puts the same books on your other phones and on the web. If your account already has other books, finode asks which to keep and saves the others as a backup file first. **Turn off sync** keeps your books on the phone and in your account; from then on they are apart. Import, AI assistants and deleting your account need sync.

Keep a backup file safe from time to time, especially before experiments.

## If you are running finode yourself

Nightly database dumps, deployment and configuration are described in [Data and operations](../architecture/data-and-ops.md).
