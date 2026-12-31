import XCTest

/// Settings, one after another, on a phone with books of its own.
final class SettingsJourney: Journey {
    func testTheNameTheCurrencyTheLookAndTheOrderOfTheTypes() async throws {
        try await household()
        start()
        go("Settings")
        tap("Name", part: true)
        type("First name", "Asha")
        type("Last name", "Rao")
        rest()
        tap("Save")
        shows("Asha Rao", part: true)
        tap("Currency", part: true)
        tap("KWD", part: true)
        shows("KWD", part: true)
        for look in ["Dark", "Light", "Automatic"] {
            tap("Appearance", part: true)
            tap(look)
        }
        tap("Order of account types")
        shows("Reserve", part: true)
        back()
        let profile = try await books.profile()
        same("KWD", profile.defaultCurrency)
        same("Asha", profile.firstName)
    }

    func testBooksAreBackedUpAndExported() async throws {
        try await household { try await $0.spend("Taj", "900") }
        start()
        go("Settings")
        shows("Not yet", part: true)
        tap("Back up", part: true)
        tap("Close")
        shows("Not yet", part: true) // closed without keeping the file anywhere
        tap("Export")
        tap("Spreadsheet", part: true)
        tap("Close")
        tap("Export")
        tap("Ledger file", part: true)
        tap("Close")
    }

    func testRemindersAndCrashReportsAreTurnedOnAndOff() async throws {
        start()
        go("Settings")
        turn("Send crash reports")
        turn("Send crash reports")
        turn("Card bill reminders")
        let ask = XCUIApplication(bundleIdentifier: "com.apple.springboard").buttons["Allow"]
        if ask.waitForExistence(timeout: 5) { ask.tap() }
        turn("Card bill reminders")
        shows("Send crash reports", part: true)
    }

    func testAnImportNeedsSyncAndHelpIsOnTheWeb() async throws {
        start()
        go("Settings")
        tap("Import", part: true)
        shows("Sync your books")
        back()
        visits("Help")
        visits("Privacy policy")
    }
}
