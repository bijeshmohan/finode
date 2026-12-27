# finode for Android

The native Android app: Kotlin and Jetpack Compose. It shares no code with the web app or the iOS app; it talks only to
the JSON API under `/api` (see `docs/developer/api.md`), signing in through `/api/auth/token` and keeping the session in
the Android Keystore.

## Run it

1. Install Android Studio and open this `android/` folder.
2. Start the API (`make run` at the repository root). The emulator reaches it at `http://10.0.2.2:8000`, the default
   `finodeApiUrl` in `gradle.properties`.
3. Run the `app` configuration.

To use a real server, set `finodeApiUrl=https://your-server` in `~/.gradle/gradle.properties` (or pass
`-PfinodeApiUrl=...`). Only https is allowed, except the emulator's own `10.0.2.2` in a debug build.

## A build for Google Play

Make the upload key once and keep it, with its passwords, somewhere safe outside the repository:

`keytool -genkeypair -v -keystore finode-upload.jks -alias finode -keyalg RSA -keysize 4096 -validity 10000`

In `~/.gradle/gradle.properties` (never in this repository):

```
finodeApiUrl=https://your-server
finodeKeyFile=/path/to/finode-upload.jks
finodeKeyFilePassword=…
finodeKeyAlias=finode
finodeKeyPassword=…
```

Then `./gradlew bundleRelease -PfinodeVersionCode=2` (a higher number on every upload) writes
`app/build/outputs/bundle/release/app-release.aab`. A release stops when the address is not https. It is shrunk by R8,
which a debug build is not, so try it on a phone before it goes out: `./gradlew installRelease`.

## Checks

`./gradlew testDebugUnitTest assembleDebug lintDebug`. The unit tests hold the money and date formatting to
`shared/examples/format_cases.json`, the same cases the server and the web app answer, and the entry rules (which lines
carry a category) to the server's. CI runs them in `.github/workflows/android.yml`, keeps the debug APK as an artifact,
and makes the release bundle without a signature.

## Reading a crash report

A release's report ([observability.md](../docs/developer/reference/observability.md), "Crash reports") names shrunk code.
Keep `app/build/outputs/mapping/release/mapping.txt` of every build you upload (Google Play keeps the one inside the
bundle too). Put the report's places in a file, one a line, each with `    at ` before it, and run
`retrace mapping.txt places.txt` (Android SDK, `cmdline-tools`).

## What is here

| Path | What |
|---|---|
| `data/api/` | The API client (OkHttp + kotlinx.serialization), renewing the sign-in on a 401 |
| `data/auth/TokenStore.kt` | The session sealed with a Keystore key, excluded from backups |
| `lock/AppLock.kt` | The app lock: asks when finode opens (also when Android had ended it) and after a minute away, and keeps the books out of the recent apps |
| `crash/CrashReports.kt` | What finode says of a crash, if the person allows it |
| `money/` | Amounts (signed, sign before the currency) and days in finode's words |
| `data/books/` | The person's books on the phone and the pages worked out from them (see Offline) |
| `entry/Kinds.kt` | What each kind of entry offers on each side |
| `entry/Card.kt` | The Add screen's card worked out: its rows, what each comes to, what the envelopes can cover |
| `ui/` | The screens, a package for each area: `accounts/`, `categories/`, `entry/` (Add and Edit), `envelopes/`, `people/`, `settings/`, `tags/`, `transactions/`; `app/` holds what is around them (sign-in, the tabs, the lock, To-do; `PageStack.kt` the open pages and what a back swipe shows) and `components/` what several of them draw with |

## Offline and opening instantly

The phone apps work without a network, the same way on both (here `data/api/ViewCache.kt`, `data/api/Prefetch.kt`, `data/api/Outbox.kt`, `data/sync/OutboxWorker.kt`):

- **The books on the phone.** Every page that shows the books (Envelopes and an envelope, To sort, Accounts and an
  account with its billing cycles and months, Categories and a category, Transactions and an entry, People and what was
  done with them, Tags, Coming up, To-do) is worked out on the phone from its own copy of the books (`data/books/`: `Copy.kt` brings it up to date, `SqliteShelf.kt` keeps it, `Ledger.kt` and the `…Pages.kt` files read it), so it needs no
  network at all. The first start downloads the books from `GET /api/sync`; after that the app asks only for what changed: when it
  opens, comes back to the front, reads one of these pages (at most every 30 seconds) or saves something. What arrives
  is kept in one database transaction and checked against the server's totals; a copy that does not add up is
  downloaded again (`docs/developer/reference/sync.md`). The rules are the server's, written again here, and
  `shared/examples/worked` holds both to the same answers: change one, change the other. Until the first download is
  done, or with a server that has no feed, these pages come from the server like the rest.
- **Reading, saved first.** What the server still answers (Home, the profile and the forms of what is done with people; `GET` under `/api`) is kept on the phone, one file per address, in storage that
  is not backed up. A screen opens at once on that copy and takes the server's answer when it comes; an error shows
  only when there is nothing else to show. The app starts the same way: the saved session and profile open the tabs,
  and the server's replace them.
- **Reading ahead.** Online (on start, on coming back to the front, after any change), the app brings the books up to
  date and reads what the server still answers: Home (the widgets' figure) and the profile.
  Saved answers the server has not given again for a month are cleared away.
  The session's day may be old in a copy, so the phone's own
  date stands in until the server answers.
- **Saving on the phone first.** Recording, changing, deleting and sorting an entry, moving money between envelopes,
  and adding, changing, closing or merging accounts, categories, envelopes and tags are done to the books on the phone at once, online or not (`data/books/Changes.kt`, `Keeping.kt`), and every page shows them.
  Each is an action that waits in the same SQLite file (`data/books/Waiting.kt`) and goes to `POST /api/sync` with its own
  key, oldest first, right away or when the network returns (`data/sync/OutboxWorker.kt` sends while the app is closed). A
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
  recorded offline waits in the older queue (`data/api/Outbox.kt`, `POST /api/entries` with an `Idempotency-Key`), listed
  under "Waiting to sync" on Transactions.
- **Signing out** on purpose deletes the books, the saved screens and anything still waiting; it asks first while
  something has not reached the server. A sign-in that runs out keeps the books and what waits; they go when another
  person signs in. Being offline never signs anyone out.

The money rules (account types, the budget's edge, categories) are the server's: the app shows what the views say and
the server refuses anything else.

## Type

Words and figures are set in Google Sans Flex (SIL Open Font License 1.1, https://github.com/google/fonts/tree/main/ofl/googlesansflex),
bundled as `app/src/main/res/font/google_sans_flex.ttf`: `GoogleSansFlex[ROND,opsz,slnt,wdth,wght].ttf` pinned with
fontTools `varLib.instancer` to width 100, slant 0, roundness 0 and no optical size, weight 400-700 kept variable, then
`pyftsubset --no-hinting` to the Latin range plus the rupee sign. Every text style takes tabular digits (`tnum`), so amounts
line up (`ui/components/Theme.kt`).

## Widgets and shortcuts

Two home screen widgets (`widget/Widgets.kt`, plain `RemoteViews`, no extra library): **Left to spend** (the label,
the month, the figure, the month's bar; tapping opens Budgets) and **Coming up** (the next three payments
before the month ends; tapping opens Transactions). They draw a snapshot the app saves, already worded, at the start and
after every change (`WidgetFeed.refresh`), so they never call the server themselves; signing out clears it. A long
press on the icon offers New transaction, Transactions and Budgets (`res/xml/shortcuts.xml`; `MainActivity` hands the
intent's `open` extra to `ui/app/Shortcuts.kt`).
