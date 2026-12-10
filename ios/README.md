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
4. Run the `Finode` scheme on a simulator. To run on your own iPhone, pick your Apple ID team under Signing.

To use a real server, run `FINODE_API_URL=https://your-server xcodegen`, or change `FINODE_API_URL` in the project's
build settings. Only https is allowed, except a local server.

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
| `Finode/Entry/Kinds.swift` | What each kind of entry offers, and which line carries a category |
| `Finode/UI/` | Sign-in, Home, Transactions, Add |

## Offline

The phone apps work without a network, the same way on both (here `Finode/Api/Offline.swift`):

- **Reading.** Every screen's answer (`GET` under `/api`) is kept on the phone, one file per address, in storage that
  is not backed up. Offline, a screen opens from that copy; one never opened says so. Online, the app also reads the
  Add screen's choices, Home, Transactions, Budgets, Accounts and Categories, so they are there for the next time.
  Offline, the session's day may be old, so the phone's own date stands in until the server answers.
- **Adding.** A new entry saved offline waits on the phone with its own key (a UUID) and is listed under "Waiting to
  sync" on Home and Transactions; the offline bar counts them. Balances and budgets do not include it until it is sent.
  Changing or deleting an entry, a repeat or a recurring rule, and every other action, need the network.
- **Syncing.** When the network returns (and on start, and on coming back to the front on iOS; Android also sends
  from a WorkManager job while the app is closed) the entries go oldest first to `POST /api/entries` with the key as
  `Idempotency-Key`, so a send whose answer was lost is never recorded twice. One the server refuses (a category rule,
  an account closed since) stays in the list with the server's reason, to try again or delete; it never holds up the
  others. No network, a sign-in that needs renewing, or a busy server stops the run until the next time.
- **Signing out** on purpose deletes the saved screens and anything still waiting. Entries left by someone else are
  dropped when another person signs in. Being offline never signs anyone out.

The money rules (account types, the budget's edge, categories) are the server's: the app shows what the views say and
the server refuses anything else.
