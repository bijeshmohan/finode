# Staying ready for the app stores

finode will be in the App Store and Google Play one day; there is no date yet. Until then both phone apps are kept so that they could be sent in at any time (the owner's rule, 2026-12-25). Nobody has to add anything for the stores with each change: this page is what to check so that a change does not undo what is already right.

Making a build for a store is in [ios/README.md](../../../ios/README.md) and [android/README.md](../../../android/README.md). The public pages and the settings behind them are in [Data and operations](data-and-ops.md).

## When a change does this, do that

| The change | What goes with it |
|---|---|
| Keeps something new about a person, keeps it longer, or sends it to anyone new (an AI service, analytics, email), or sends more in a crash report ([observability.md](observability.md)) | The privacy policy and its date (`PrivacyPage.tsx`), both `PrivacyInfo.xcprivacy` files, and a line in the pull request saying that both stores' privacy forms change. Before anything goes to a third party, AI included, the app says what is sent and to whom, and the person agrees (Apple 5.1.2(i)) |
| Adds a library to a phone app | What it collects counts as finode's own, on both stores' forms. Prefer none |
| Asks for a permission (camera, microphone, contacts, photos, notifications) | Ask when the person uses the feature, never at launch. On the iPhone, a sentence in `project.yml` saying what it is for; on Android, only that permission in the manifest. The rest of the app works when the answer is no. Use the system's own picker instead where there is one (Apple 5.1.1(iii)) |
| Uses one of Apple's listed APIs (saved settings, file dates, disk space, time since start, active keyboards) | Its reason in the `PrivacyInfo.xcprivacy` of the app or widget that uses it |
| Touches sign-up, sign-in, Settings or the public pages | These stay: Delete my account within reach inside both apps, and `/privacy`, `/help` and `/delete-account` open without signing in. Both apps work without an account (Apple 5.1.1(v)): an account is asked for only to sync |
| Adds signing in with Google or another company | Apple then asks for a second way that keeps the person's email private, such as Sign in with Apple (4.8) |
| Keeps a new file on the phone | Whether the phone's own backup (iCloud, Google) takes it: the books are in, the sign-in and what can be read again are not. The privacy policy says so |
| Charges for something, or hints at paying | Ask the owner first: anything unlocked inside the iPhone app has to be sold through Apple (3.1.1), and Google has rules of its own |
| Shows notifications or widgets | finode works without them, the person turns them on themselves (as with bill reminders), and none advertises anything (Apple 4.5.4) |
| Shows a web page inside an app, or leaves a screen half built | Features are native, not a web page in a frame (4.2), and nothing says "coming soon" or leads nowhere (2.1) |
| Changes the server's address or how the apps connect | Release builds use https only, and no address is written in the repository |

Only public system APIs are used, and no app downloads code to run (2.5.1, 2.5.2).

## What CI already checks

- **iPhone** (`.github/workflows/ios.yml`): the Release build, both privacy files, matching versions in the app and its widgets, the encryption answer and the https address.
- **Android** (`.github/workflows/android.yml`): the release bundle shrunk by R8, and lint on the release. A class found by name at run time needs a keep rule, or it works in debug and breaks in release.

Neither run opens a release build on a phone, and neither can tell whether the privacy answers are true.

## Requirements that move

Checked on 2026-12-25. Look again before a release, since both stores raise these about once a year:

- **Google Play:** new apps and updates target Android 16 (API 36) since 2026-08-31. finode targets 36. [Google's page](https://support.google.com/googleplay/android-developer/answer/11926878)
- **App Store:** built with Xcode 26 or later and the iOS 26 SDK since 2026-04-28. finode's CI builds with Xcode 27. [Apple's page](https://developer.apple.com/news/upcoming-requirements/)

The rules themselves: [App Review Guidelines](https://developer.apple.com/app-store/review/guidelines/), and Google's [User Data policy](https://support.google.com/googleplay/android-developer/answer/10144311) and [account deletion rules](https://support.google.com/googleplay/android-developer/answer/13327111).
