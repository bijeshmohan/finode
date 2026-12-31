import XCTest

/// Sync: signing in, a new account, the code, books in both places, and what stands in the way.
final class SyncJourney: Journey {
    private func household() throws -> Server { try Server("household") }

    private func sync() {
        start()
        go("Settings")
        tap("Sync", part: true)
    }

    private func credentials() {
        type("Email", "asha@example.com")
        type("Password", "long enough\n")
    }

    private func signedIn() throws {
        site.books = try household()
        sync()
        tap("Sign in")
        credentials()
        shows("Signed in as", part: true)
        noPassword(within: 3)
    }

    func testSigningInBringsTheAccountsBooksAndTurningSyncOffLeavesThemHere() async throws {
        try signedIn()
        let here = try await books.accounts().kinds.flatMap(\.cards).map(\.name)
        XCTAssertTrue(here.contains("HDFC"))
        tap("Sync now")
        shows("Up to date.", part: true)
        tap("Sign out other devices", "Cancel")
        tap("Sign out other devices", "Sign out other devices")
        shows("Your other devices are signed out.")
        site["POST /api/auth/sign-out-others"] = (500, "{}")
        tap("Sign out other devices", "Sign out other devices")
        shows("finode is having trouble. Please try again.")
        site.gone = true
        tap("Sync now")
        shows("Can't reach finode", part: true)
        site.gone = false
        tap("Turn off sync", "Cancel")
        tap("Turn off sync", "Turn off")
        shows("Sync your books")
    }

    func testTwoStepSignInIsTurnedOnAndOff() async throws {
        let key = #"{"factor_id": "f", "secret": "ABCDEFGH", "uri": "otpauth://totp/finode"}"#
        try signedIn()
        site["GET /api/auth/two-step"] = (404, "{}")
        site["POST /api/auth/two-step/start"] = (200, key)
        tap("Two-step sign-in", part: true)
        tap("Try again")
        site["GET /api/auth/two-step"] = (200, #"{"on": false}"#)
        tap("Try again")
        shows("ABCD EFGH", part: true)
        tap("Copy the key")
        shows("Key copied", part: true)
        site["POST /api/auth/two-step/on"] = (400, #"{"detail": {"message": "Start again.", "code": "start-again"}}"#)
        type("The code it shows", "111111")
        tap("Turn on")
        shows("Start again.")
        site["POST /api/auth/two-step/on"] = (200, #"{"on": true, "session": \#(Site.pair(access: "new"))}"#)
        site["GET /api/auth/two-step"] = (200, #"{"on": true}"#)
        type("The code it shows", "123456")
        tap("Turn on")
        tap("Two-step sign-in", part: true)
        shows("It is on", part: true)
        site["POST /api/auth/two-step/off"] = (200, #"{"on": false}"#)
        site["GET /api/auth/two-step"] = (200, #"{"on": false}"#)
        type("The code it shows", "123456")
        tap("Turn off")
        shows("Off", part: true)
    }

    func testSigningInWithTwoStepAsksForTheCodeAndSaysWhatToDoWithoutOne() async throws {
        site.books = try household()
        site["POST /api/auth/token"] = (403, #"{"detail": {"message": "Enter the code.", "code": "code-needed", "pending": "half"}}"#)
        site["POST /api/auth/token/code"] = (400, #"{"detail": {"message": "That code is wrong.", "code": "code-wrong"}}"#)
        sync()
        tap("Sign in")
        credentials()
        shows("Enter your code")
        tap("I can’t get a code")
        shows("Without the app", part: true)
        tap("Back")
        type("Password", "long enough\n")
        shows("Enter your code")
        type("Code", "000000")
        tap("Sign in")
        shows("That code is wrong.")
        site["POST /api/auth/token/code"] = (400, #"{"detail": {"message": "That took too long.", "code": "session-ended"}}"#)
        type("Code", "000000")
        tap("Sign in")
        shows("That took too long.")
        site["POST /api/auth/token/code"] = nil
        type("Password", "long enough\n")
        type("Code", "123456")
        tap("Sign in")
        shows("Signed in as", part: true)
    }

    func testAWrongPasswordIsSaidAndThePagesOnTheWebAreATapAway() async throws {
        site["POST /api/auth/token"] = (401, #"{"detail": "Wrong email or password."}"#)
        sync()
        tap("Sign in")
        credentials()
        shows("Wrong email or password.")
        noPassword(within: 3)
        for page in ["Forgotten your password?", "Privacy policy", "Help"] { visits(page) }
        site["POST /api/auth/token"] = (403, #"{"detail": {"message": "Confirm it.", "code": "email-not-confirmed"}}"#)
        type("Password", "long enough\n")
        shows("Enter the code we emailed to asha@example.com.")
        site["POST /api/auth/token/sign-up/code"] = (429, #"{"detail": "Wait a minute."}"#)
        tap("Send a new code")
        shows("Wait a minute.")
        site["POST /api/auth/token/sign-up/code"] = (202, "{}")
        tap("Send a new code")
        shows("A new code is on its way.")
        tap("Back")
        tap("Create an account")
        shows("Confirm password")
        tap("I already have an account")
        gone("Confirm password")
    }

    func testAnInvitedPersonReadsTheNoticeAndSignsInNextWhenThatIsWhatIsLeft() async throws {
        site.books = try household()
        site["GET /api/auth/options"] = (200, #"{"signup_enabled": true, "reset_enabled": true, "test_notice": true}"#)
        site["POST /api/auth/token/sign-up"] = (201, #"{"signed_in": false}"#)
        sync()
        tap("Create an account")
        shows("You need an invite code.")
        type("Email", "asha")
        type("Password (8 characters or more)", "short")
        type("Confirm password", "short")
        type("Invite code", "FRIEND")
        rest()
        tap("Create account")
        shows("Enter a valid email address.")
        type("Email", "asha@example.com")
        rest()
        tap("Create account")
        shows("Use at least 8 characters for the password.")
        type("Password (8 characters or more)", "long enough")
        rest()
        tap("Create account")
        shows("The passwords do not match.")
        type("Confirm password", "long enough")
        rest()
        tap("Create account")
        shows("Please read the notice and tick the box to continue.")
        turn("I understand this is a test and have read the notice above.")
        tap("Create account")
        shows("Your account is ready. Sign in to continue.")
        XCTAssertTrue(site.sent("POST /api/auth/token/sign-up").contains("FRIEND"))
    }

    func testANewAccountTakesThePhonesBooksOnceTheEmailedCodeIsGiven() async throws {
        try await begin { try await $0.newAccount(NewAccount(name: "HDFC", type: "assets.cash", balance: "500", statementDay: nil, dueDay: nil)) }
        site["POST /api/auth/token/sign-up"] = (201, #"{"signed_in": false, "check_email": true}"#)
        sync()
        tap("Create an account")
        type("Email", "asha@example.com")
        type("Password (8 characters or more)", "long enough")
        type("Confirm password", "long enough")
        rest()
        tap("Create account")
        shows("Enter the code we emailed to asha@example.com.")
        type("Code", "123456")
        if app.buttons["Confirm"].exists { tap("Confirm") }
        shows("Signed in as", part: true)
        XCTAssertTrue(site.books.all("accounts").contains { $0.body.contains("HDFC") }, "the account has the phone's books")
    }

    func testWhenBothHaveBooksThePersonPicks() async throws {
        try await begin { try await $0.newAccount(NewAccount(name: "Purse", type: "assets.cash", balance: "5", statementDay: nil, dueDay: nil)) }
        site.books = try household()
        sync()
        tap("Sign in")
        credentials()
        shows("Your account already has books")
        shows("This phone has 1 account and 1 transaction.", part: true)
        tap("Cancel")
        type("Password", "long enough\n")
        tap("Use my account’s")
        shows("Signed in as", part: true)
        let here = try await books.accounts().kinds.flatMap(\.cards).map(\.name)
        XCTAssertFalse(here.contains("Purse"))
    }

    func testASignInThatRanOutPausesSyncAndSigningInAgainGoesOn() async throws {
        try signedIn()
        site["GET /api/sync"] = (401, "{}")
        site["GET /api/auth/two-step"] = (401, "{}")
        site["POST /api/auth/token/refresh"] = (401, "{}")
        tap("Sync now")
        shows("Sync is paused")
        tap("Turn off sync", "Cancel")
        site["GET /api/sync"] = nil
        site["GET /api/auth/two-step"] = nil
        tap("Sign in")
        credentials()
        shows("Signed in as", part: true)
    }

    func testAnAppTooOldForTheServerSaysSoAndWorksOn() async throws {
        try signedIn()
        site["GET /api/sync"] = (426, #"{"detail": {"message": "Update finode.", "code": "app-too-old", "update_url": "https://example.com/finode"}}"#)
        site["POST /api/sync"] = site["GET /api/sync"]
        tap("Sync now")
        shows("Update finode to sync")
        tab("Accounts")
        shows("Update finode to go on syncing")
    }

    func testWhatTheServerCouldNotMakeIsDecidedOnByThePerson() async throws {
        try signedIn()
        site["POST /api/sync"] = (200, #"{"status": "refused", "reason": "The limit of envelopes is reached."}"#)
        tab("Envelopes")
        for name in ["Gifts", "Books"] {
            tap("New envelope")
            type("Name", name)
            rest()
            tap("Add envelope")
        }
        tap("2 changes couldn’t be saved")
        shows("This couldn’t be saved")
        shows("The limit of envelopes is reached.", part: true)
        tap("Discard")
        tap("1 change couldn’t be saved")
        tap("Not now")
        site["POST /api/sync"] = nil
        tap("1 change couldn’t be saved", "Try again")
        gone("1 change couldn’t be saved")
        try await soon("one of them is there") { site.books.all("envelopes").contains { $0.body.contains("Books") } }
        XCTAssertFalse(site.books.all("envelopes").contains { $0.body.contains("Gifts") })
    }

    func testACategoryClosedElsewhereSaysSoAndIsRestoredFromItsPage() async throws {
        try signedIn()
        tab("Categories")
        tap("Expense")
        tap("Groceries", part: true)
        shows("More")
        let id = try await books.category(named: "Groceries")
        try site.books.make(.books(.removeCategory(id: id, date: "2026-09-10")))
        XCUIDevice.shared.press(.home)
        // Books read in the last half minute are not read again on coming back (Copy.fresh).
        try await Task.sleep(for: .seconds(31))
        let asked = site.asked.count { $0.hasPrefix("GET /api/sync") }
        app.activate()
        try await soon("the books are read again") { site.asked.count { $0.hasPrefix("GET /api/sync") } > asked }
        shows("nothing new can be labelled with it.", part: true)
        // The phone has no room for the change, and the server does not take it either.
        noRoom("waiting")
        tap("Restore category")
        shows("Couldn't change this category")
        tap("OK")
        roomAgain()
        tap("Restore category")
        gone("Restore category")
        try await soon("open again") { try await books.categoryChoices("expense").contains { $0.id == id } }
    }
}
