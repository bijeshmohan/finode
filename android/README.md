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
| `entry/Kinds.kt` | What each kind of entry offers, and which line carries a category |
| `ui/` | Sign-in, Home, Transactions, Add |

The money rules (account types, the budget's edge, categories) are the server's: the app shows what the views say and
the server refuses anything else.
