# finode for Android

The native Android app: Kotlin and Jetpack Compose. It shares no code with the web app or the iOS app; it talks only to
the JSON API under `/api` (see `docs/developer/api.md`), signing in through `/api/auth/token` and keeping the session in
the Android Keystore.

## Run it

1. Install Android Studio and open this `android/` folder.
2. Start the API (`make run` at the repository root). The emulator reaches it at `http://10.0.2.2:8000`, the default
   `finodeApiUrl` in `gradle.properties`.
3. Run the `app` configuration.

A debug build is **finode Dev**, blue (`app.finode.dev`): an app of its own, so it sits on the same phone as the finode
from Google Play (`app.finode`), with its own books and sign-in. A build made before 2026-12-30 was `app.finode` too: turn
sync on or save a backup in it before you delete it.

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

Everything runs on the computer (Robolectric), with no phone or emulator. Most files test one part; the `…JourneyTest`s use
the whole app as a person does: they fill the phone's books, tap and type what is on screen (`Journey.kt`), and read the
result off the screen and out of the books, with a small server on the computer where sync needs one. Every change comes
with its tests (AGENTS.md, "Testing"), a new way through the app with a journey.
`./gradlew createDebugUnitTestCoverageReport`, then
`python3 ../scripts/phone_coverage.py android "$(find app/build/reports/coverage -name report.xml | head -1)"`, lists every
line that no test runs. CI fails under 100%. What only Android itself can run is marked `// no test can run this:
<the reason>` and left out.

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
| `ui/` | The screens, a package for each area: `accounts/`, `categories/`, `entry/` (Add and Edit), `envelopes/`, `contacts/`, `settings/`, `tags/`, `transactions/`; `app/` holds what is around them (sign-in, the tabs, the lock, To-do; `PageStack.kt` the open pages and what a back swipe shows) and `components/` what several of them draw with |

## Offline and opening instantly

The phone apps work without a network, the same way on both (here `data/api/Prefetch.kt`, `data/sync/SendWorker.kt`):

- **The books on the phone.** Every page that shows the books (Envelopes and an envelope, To sort, Accounts and an
  account with its billing cycles and months, Categories and a category, Transactions and an entry, Contacts and what was
  done with them, Tags, Coming up, To-do) is worked out on the phone from its own copy of the books (`data/books/`: `Copy.kt` brings it up to date, `SqliteShelf.kt` keeps it, `Ledger.kt` and the `…Pages.kt` files read it), so it needs no
  network at all. **Without an account the books are only here** (`docs/developer/reference/sync.md`, "Books that only the
  phone has"). With sync on they are downloaded once from `GET /api/sync`; after that the app asks only for what changed: when it
  opens, comes back to the front, reads one of these pages (at most every 30 seconds) or saves something. What arrives
  is kept in one database transaction and checked against the server's totals; a copy that does not add up is
  downloaded again (`docs/developer/reference/sync.md`). The rules are the server's, written again here, and
  `shared/examples/worked` holds both to the same answers: change one, change the other.
- **Saving on the phone first.** Recording, changing, deleting and sorting an entry, moving money between envelopes,
  adding, changing, closing or merging accounts, categories, envelopes and tags, and everything done with contacts (who they
  are, lending, borrowing, sharing, settling up, forgiving) are done to the books on the phone at once, online or not (`data/books/Changes.kt`, `Keeping.kt`, `Dealings.kt`), and every page shows them.
  Each is an action that waits in the same SQLite file (`data/books/Waiting.kt`) and goes to `POST /api/sync` with its own
  key, oldest first, right away or when the network returns (`data/sync/SendWorker.kt` sends while the app is closed). A
  change stays on top of the copy until the server's rows come back with it, and leaves in the transaction that brings
  them, so nothing flickers and nothing is counted twice. `shared/examples/worked/changes.json` holds what each action
  does to what the server does.
- **What a change is based on.** A form takes `Api.seen` before it reads the entry, and hands it back on saving: the
  server then knows whether the person had seen what was last done to it elsewhere. If not, the later of the two stands,
  and nobody is asked (`made` in `docs/developer/reference/sync.md`).
- **When the server can't.** Only money it can't place is refused (its account was deleted elsewhere, say). It leaves
  the pages (they show the server's books) and a bar over them asks: try again or discard. What was done after it to the same entry waits with it, and so does what was
  done with an account, a category, an envelope or a contact that could not be added.
- **Turning sync on and off** (`Joining` in `data/api/Api.kt`, `ui/settings/SyncScreen.kt`): signing in compares the account's books with
  the phone's, and asks which to keep only when both have some. Turning it off keeps the books on the phone. A sign-in
  that runs out pauses sync: the books stay in use and what is done waits. Being offline never signs anyone out.
- **On the phone too**: Back up, Restore and Export (`Backup.kt`, `Export.kt`), and the settings. Import is the server's,
  and needs sync.
- **The phone's own backup** takes the books and what waits, never the sign-in.

The money rules (account types, the budget's edge, categories) are the server's, written again on the phone and held to
the same answers by `shared/examples/worked`; the server refuses anything else.

## Type

Words and figures are set in Google Sans Flex (SIL Open Font License 1.1, https://github.com/google/fonts/tree/main/ofl/googlesansflex),
bundled as `app/src/main/res/font/google_sans_flex.ttf`: `GoogleSansFlex[ROND,opsz,slnt,wdth,wght].ttf` pinned with
fontTools `varLib.instancer` to width 100, slant 0, roundness 0 and no optical size, weight 400-700 kept variable, then
`pyftsubset --no-hinting` to the Latin range plus the rupee sign. Every text style takes tabular digits (`tnum`), so amounts
line up (`ui/components/Theme.kt`).

## Widgets and shortcuts

Two home screen widgets (`widget/Widgets.kt`, plain `RemoteViews`, no extra library): **Left to spend** (the label,
the month, the figure, the month's bar; tapping opens Envelopes) and **Coming up** (the next three payments
before the month ends; tapping opens Transactions). They draw a snapshot the app saves, already worded, at the start and
after every change (`WidgetFeed.refresh`), so they never call the server themselves. A long
press on the icon offers New transaction, Transactions and Envelopes (`res/xml/shortcuts.xml`; `MainActivity` hands the
intent's `open` extra to `ui/app/Shortcuts.kt`).
