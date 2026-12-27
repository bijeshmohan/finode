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

### A build for the App Store

1. In `Local.xcconfig` set `FINODE_API_URL` to the production server and `DEVELOPMENT_TEAM` to your paid team. A Release
   build stops when the address is not https.
2. Raise `CURRENT_PROJECT_VERSION` in `project.yml` for every upload (`MARKETING_VERSION` is what people see), and run
   `xcodegen`.
3. In Xcode choose Any iOS Device, then Product, Archive, Distribute App.

`PrivacyInfo.xcprivacy` (the app's and the widgets') says which of Apple's listed APIs are used and why, and what finode
keeps about a person: a change to either changes the file, the privacy policy and App Privacy in App Store Connect. CI
makes the Release build without a signature and checks both files and the versions.

## Checks

`xcodebuild test -project Finode.xcodeproj -scheme Finode -destination 'platform=iOS Simulator,name=iPhone 17'` (any
iPhone simulator). The unit tests hold the money and date formatting to `shared/examples/format_cases.json`, the same
cases the server, the web app and the Android app answer, and the entry rules to the
server's. CI runs them on GitHub's Mac runners in `.github/workflows/ios.yml`.

## Reading a crash report

A report ([observability.md](../docs/developer/reference/observability.md), "Crash reports") gives each place as a
program, its build's id and how far into it: `Finode@70B89F27-…+123456`. In Xcode's Organizer, show the archive of that
version in Finder; its `dSYMs` folder has `Finode.app.dSYM`, and `dwarfdump --uuid` on it must print the same id. Then:

```bash
atos -arch arm64 -o Finode.app.dSYM/Contents/Resources/DWARF/Finode -l 0x100000000 $(printf '0x%x' $((0x100000000 + 123456)))
```

iOS makes no reports in the simulator, so trying it takes a real iPhone, with finode opened from its icon and not from
Xcode.

## What is here

| Path | What |
|---|---|
| `Finode/Data/Api/` | The API client (URLSession, Codable), renewing the sign-in on a 401 |
| `Finode/Data/Auth/TokenStore.swift` | The session in the Keychain, this device only |
| `Finode/Money/` | Amounts (signed, sign before the currency) and days in finode's words |
| `Finode/Data/Books/` | The person's books on the phone and the pages worked out from them (see Offline) |
| `Finode/Crashes/` | What finode says of a crash, if the person allows it |
| `Finode/UI/App/Lock.swift` | The app lock. Its screen has a window of its own, above sheets and full-screen pages, and covers the books in the app switcher while the lock is on |
| `Finode/Entry/Kinds.swift` | What each kind of entry offers on each side |
| `Finode/Entry/Card.swift` | The Add screen's card worked out: its rows, what each comes to, what the envelopes can cover |
| `Finode/UI/` | The screens, a folder for each area: `Accounts/`, `Categories/`, `Entry/` (Add and Edit), `Envelopes/`, `People/`, `Settings/`, `Tags/`, `Transactions/`; `App/` holds what is around them (sign-in, the tabs, the lock, To-do) and `Components/` what several of them draw with |
| `Shared/WidgetSnapshot.swift` | What the widgets show, saved by the app (`UI/App/WidgetFeed.swift`) in the app group |
| `FinodeWidgets/` | The widgets: Left to spend (home and lock screen) and Coming up |

## Widgets and shortcuts

The home screen widgets (Left to spend with the month's bar; Coming up) and the lock screen ones draw a snapshot the
app saves, already worded, each time it comes to the front and after every change, in the app group
`group.<bundle id>`; they never call the server or hold the sign-in. Opening finode brings them up to date. Xcode
registers the app group when it signs, which a paid Apple developer account allows; with a free Apple ID, if Xcode
refuses the App Groups capability, the app will not install until the widget target and both entitlements are taken
out of `project.yml`. A long press on the icon offers New transaction, Transactions and Budgets
(`UIApplicationShortcutItems` in `Info.plist`, `UI/App/QuickActions.swift`).

## Offline and opening instantly

The phone apps work without a network, the same way on both (here `Finode/Data/Api/Offline.swift`, `Finode/Data/Api/Prefetch.swift`, `Finode/Data/Api/BackgroundSend.swift`):

- **The books on the phone.** Every page that shows the books (Envelopes and an envelope, To sort, Accounts and an
  account with its billing cycles and months, Categories and a category, Transactions and an entry, People and what was
  done with them, Tags, Coming up, To-do) is worked out on the phone from its own copy of the books (`Finode/Data/Books/`: `Copy.swift` brings it up to date, `SqliteShelf.swift` keeps it, `Ledger.swift` and the `…Pages.swift` files read it), so it needs no
  network at all. The first start downloads the books from `GET /api/sync`; after that the app asks only for what changed: when it
  opens, comes back to the front, reads one of these pages (at most every 30 seconds) or saves something. What arrives
  is kept in one database transaction and checked against the server's totals; a copy that does not add up is
  downloaded again (`docs/developer/reference/sync.md`). The rules are the server's, written again here, and
  `shared/examples/worked` holds both to the same answers: change one, change the other. Until the first download is
  done, or with a server that has no feed, these pages come from the server like the rest.
- **Reading, saved first.** What the server still answers (Home, the profile and the forms of what is done with people; `GET` under `/api`) is kept on the phone, one file per address, in
  storage that is not backed up. A screen opens at once on that copy and takes the server's answer when it comes
  (online or not), so pages never wait on the network; placeholder shapes show only for a page the phone has no copy
  of, and an error only when there is nothing to show. Forms the server answers whose fields start from what they read (opening balance, forgive) wait for it, so nothing is changed from an old copy. The app starts the same
  way: the saved session and profile open the tabs, and the server's replace them.
- **Reading ahead.** Online (on start, on coming back to the front, after any change), the app brings the books up to
  date and reads what the server still answers: Home (the widgets' figure) and the profile.
  Saved answers the server has not given again for a month are cleared away.
  The session's day may be old in a copy, so the phone's own
  date stands in until the server answers.
- **Saving on the phone first.** Recording, changing, deleting and sorting an entry, moving money between envelopes,
  and adding, changing, closing or merging accounts, categories, envelopes and tags are done to the books on the phone at once, online or not (`Finode/Data/Books/Changes.swift`, `Keeping.swift`), and every page shows them.
  Each is an action that waits in the same SQLite file (`Finode/Data/Books/Waiting.swift`) and goes to `POST /api/sync` with its own
  key, oldest first, right away or when the network returns (`Finode/Data/Api/BackgroundSend.swift` finishes as the app is left, and asks iOS for another go later). A
  change stays on top of the copy until the server's rows come back with it, and leaves in the transaction that brings
  them, so nothing flickers and nothing is counted twice. `shared/examples/worked/changes.json` holds what each action
  does to what the server does.
- **What a change is based on.** A form takes `Api.seen` before it reads the entry, and hands it back on saving: what
  someone else did meanwhile is a clash, never written over unseen, even when a sync brought it in while the form was
  open. The person's own earlier changes are not clashes.
- **When the server won't.** A change that is refused, clashes, or whose entry was deleted elsewhere leaves the pages
  (they show the server's books) and a bar over them asks: try again or discard; keep mine or the other; save it again
  or leave it deleted. What was done after it to the same entry waits with it, and so does what was
  done with an account, a category or an envelope that could not be added.
- **Still the server's to do**: anything with a person on it, and the settings. What waits on the phone is sent first, so they are done in order. A *new* entry with a person
  recorded offline waits in the older queue (`Finode/Data/Api/Offline.swift`, `POST /api/entries` with an `Idempotency-Key`), listed
  under "Waiting to sync" on Transactions.
- **Signing out** on purpose deletes the books, the saved screens and anything still waiting; it asks first while
  something has not reached the server. A sign-in that runs out keeps the books and what waits; they go when another
  person signs in. Being offline never signs anyone out.

The money rules (account types, the budget's edge, categories) are the server's: the app shows what the views say and
the server refuses anything else.
