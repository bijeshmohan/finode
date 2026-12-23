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
`-PfinodeApiUrl=...`). Only https is allowed, except the emulator's own `10.0.2.2`.

## Checks

`./gradlew testDebugUnitTest assembleDebug lintDebug`. The unit tests hold the money and date formatting to
`backend/tests/format_cases.json`, the same cases the server and the web app answer, and the entry rules (which lines
carry a category) to the server's. CI runs them in `.github/workflows/android.yml` and keeps the debug APK as an
artifact.

## What is here

| Path | What |
|---|---|
| `api/` | The API client (OkHttp + kotlinx.serialization), renewing the sign-in on a 401 |
| `auth/TokenStore.kt` | The session sealed with a Keystore key, excluded from backups |
| `money/` | Amounts (signed, sign before the currency) and days in finode's words |
| `books/` | The person's books on the phone and the pages worked out from them (see Offline) |
| `entry/Kinds.kt` | What each kind of entry offers, and which line carries a category |
| `ui/` | Sign-in, the tabs (Envelopes, Accounts, Categories, Tags), Transactions, Add |

## Offline and opening instantly

The phone apps work without a network, the same way on both (here `api/ViewCache.kt`, `api/Prefetch.kt`, `api/Outbox.kt`, `sync/OutboxWorker.kt`):

- **The books on the phone.** Every page that shows the books (Envelopes and an envelope, To sort, Accounts and an
  account with its billing cycles and months, Categories and a category, Transactions and an entry, People and what was
  done with them, Tags, Coming up, To-do) is worked out on the phone from its own copy of the books (`books/`: `Copy.kt` brings it up to date, `SqliteShelf.kt` keeps it, `Ledger.kt` and the `…Pages.kt` files read it), so it needs no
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

## Type

Words and figures are set in Google Sans Flex (SIL Open Font License 1.1, https://github.com/google/fonts/tree/main/ofl/googlesansflex),
bundled as `app/src/main/res/font/google_sans_flex.ttf`: `GoogleSansFlex[ROND,opsz,slnt,wdth,wght].ttf` pinned with
fontTools `varLib.instancer` to width 100, slant 0, roundness 0 and no optical size, weight 400-700 kept variable, then
`pyftsubset --no-hinting` to the Latin range plus the rupee sign. Every text style takes tabular digits (`tnum`), so amounts
line up (`ui/Theme.kt`).

## Widgets and shortcuts

Two home screen widgets (`widget/Widgets.kt`, plain `RemoteViews`, no extra library): **Left to spend** (the label,
the month, the figure, the month's bar; tapping opens Budgets) and **Coming up** (the next three payments
before the month ends; tapping opens Transactions). They draw a snapshot the app saves, already worded, at the start and
after every change (`WidgetFeed.refresh`), so they never call the server themselves; signing out clears it. A long
press on the icon offers New transaction, Transactions and Budgets (`res/xml/shortcuts.xml`; `MainActivity` hands the
intent's `open` extra to `ui/Shortcuts.kt`).
