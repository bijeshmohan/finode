# finode for iOS

The native iOS app: Swift and SwiftUI, iOS 26 and later (the design is Liquid Glass). It shares no code with the web app or the Android app; it
talks only to the JSON API under `/api` (see `docs/developer/api.md`), signing in through `/api/auth/token` and keeping
the session in the Keychain on this device only.

## Run it

1. Install Xcode and XcodeGen (`brew install xcodegen`).
2. In this `ios/` folder run `xcodegen` to make `Finode.xcodeproj` (not committed: `project.yml` is the project), then
   open it.
3. Start the API (`make run` at the repository root). The simulator reaches it at `http://localhost:8000`, the
   default `FINODE_API_URL`.
4. Run the `Finode` scheme on a simulator, or on your own iPhone (below).

### Your own server, your own iPhone

What differs from one Mac to the next goes in `ios/Local.xcconfig`, which you make yourself and git ignores. Write only
the lines you need; `Finode.xcconfig` holds the defaults:

```
FINODE_API_URL = https:/$()/your-server
DEVELOPMENT_TEAM = ABCDE12345
FINODE_BUNDLE_ID = com.example.finode
```

- `FINODE_API_URL`: the server, without `/api`. `//` starts a comment in this file, so write it as `/$()/`. Only https
  is allowed, except a local server.
- `DEVELOPMENT_TEAM`: the Apple team that signs the app, needed for an iPhone. Add your Apple ID in Xcode (Settings,
  Apple Accounts), choose your team once under the Finode target's Signing & Capabilities, and copy the ID from the
  `DEVELOPMENT_TEAM` build setting.
- `FINODE_BUNDLE_ID`: only when Xcode says `app.finode` is not available to your team.

Run `xcodegen` again after making the file. Settings changed in Xcode itself are lost the next time `xcodegen` runs;
the ones in this file stay.

The iPhone needs Developer Mode on (Settings, Privacy & Security). With a free Apple ID the app opens for 7 days, then
has to be run from Xcode again; do not delete it first, or entries still waiting to sync are lost.

## Checks

`xcodebuild test -project Finode.xcodeproj -scheme Finode -destination 'platform=iOS Simulator,name=iPhone 17'` (any
iPhone simulator). The unit tests hold the money and date formatting to `backend/tests/format_cases.json`, the same
cases the server, the web app and the Android app answer, and the entry rules (which line carries a category) to the
server's. CI runs them on GitHub's Mac runners in `.github/workflows/ios.yml`.

## What is here

| Path | What |
|---|---|
| `Finode/Api/` | The API client (URLSession, Codable), renewing the sign-in on a 401 |
| `Finode/Auth/TokenStore.swift` | The session in the Keychain, this device only |
| `Finode/Money/` | Amounts (signed, sign before the currency) and days in finode's words |
| `Finode/Books/` | The person's books on the phone and the pages worked out from them (see Offline) |
| `Finode/Entry/Kinds.swift` | What each kind of entry offers, and which line carries a category |
| `Finode/UI/` | Sign-in, the tabs (Envelopes, Accounts, Categories, Tags), Transactions, Add |
| `Shared/WidgetSnapshot.swift` | What the widgets show, saved by the app (`UI/WidgetFeed.swift`) in the app group |
| `FinodeWidgets/` | The widgets: Left to spend (home and lock screen) and Coming up |

## Widgets and shortcuts

The home screen widgets (Left to spend with the month's bar; Coming up) and the lock screen ones draw a snapshot the
app saves, already worded, each time it comes to the front and after every change, in the app group
`group.<bundle id>`; they never call the server or hold the sign-in. Opening finode brings them up to date. Xcode
registers the app group when it signs, which a paid Apple developer account allows; with a free Apple ID, if Xcode
refuses the App Groups capability, the app will not install until the widget target and both entitlements are taken
out of `project.yml`. A long press on the icon offers New transaction, Transactions and Budgets
(`UIApplicationShortcutItems` in `Info.plist`, `UI/QuickActions.swift`).

## Offline and opening instantly

The phone apps work without a network, the same way on both (here `Finode/Api/Offline.swift`, `Finode/Api/Prefetch.swift`):

- **The books on the phone.** Every page that shows the books (Envelopes and an envelope, To sort, Accounts and an
  account with its billing cycles and months, Categories and a category, Transactions and an entry, People and what was
  done with them, Tags, Coming up, To-do) is worked out on the phone from its own copy of the books (`Finode/Books/`: `Copy.swift` brings it up to date, `SqliteShelf.swift` keeps it, `Ledger.swift` and the `…Pages.swift` files read it), so it needs no
  network at all. The first start downloads the books from `GET /api/sync`; after that the app asks only for what changed: when it
  opens, comes back to the front, reads one of these pages (at most every 30 seconds) or saves something. What arrives
  is kept in one database transaction and checked against the server's totals; a copy that does not add up is
  downloaded again (`docs/developer/reference/sync.md`). The rules are the server's, written again here, and
  `backend/tests/worked` holds both to the same answers: change one, change the other. Until the first download is
  done, or with a server that has no feed, these pages come from the server like the rest.
- **Reading, saved first.** What the server still answers (the forms and their choices, Home, the profile; `GET` under `/api`) is kept on the phone, one file per address, in
  storage that is not backed up. A screen opens at once on that copy and takes the server's answer when it comes
  (online or not), so pages never wait on the network; placeholder shapes show only for a page the phone has no copy
  of, and an error only when there is nothing to show. Forms whose fields start from what they read (an account's,
  a category's, editing an entry, opening balance, forgive, move money, a bill sent to you) wait for the server, so
  nothing is changed from an old copy; a new entry's Add screen opens on its saved choices. The app starts the same
  way: the saved session and profile open the tabs, and the server's replace them.
- **Reading ahead.** Online (on start, on coming back to the front, after any change), the app brings the books up to
  date and reads what the server still answers: the Add screen's choices, Home (the widgets' figure) and the profile.
  While the phone has no copy of the books, it reads every page instead, the ones behind the main pages at most every
  15 minutes and four at a time.
  The session's day may be old in a copy, so the phone's own
  date stands in until the server answers.
- **Adding.** A new entry saved offline waits on the phone with its own key (a UUID) and is listed under "Waiting to
  sync" on Transactions; the offline bar counts them. Balances and budgets do not include it until it is sent.
  Changing or deleting an entry, and every other action, need the network.
- **Syncing.** When the network returns (and on start, and on coming back to the front on iOS; Android also sends
  from a WorkManager job while the app is closed) the entries go oldest first to `POST /api/entries` with the key as
  `Idempotency-Key`, so a send whose answer was lost is never recorded twice. One the server refuses (a category rule,
  an account closed since) stays in the list with the server's reason, to try again or delete; it never holds up the
  others. No network, a sign-in that needs renewing, or a busy server stops the run until the next time.
- **Signing out** on purpose deletes the books, the saved screens and anything still waiting. Entries left by someone else are
  dropped when another person signs in. Being offline never signs anyone out.

The money rules (account types, the budget's edge, categories) are the server's: the app shows what the views say and
the server refuses anything else.
