import SQLite3
import XCTest
@testable import Finode

/// The phone's own books and an account's, through the app's one API: turning sync on and off, what is sent, and files.
@MainActor
final class SyncedTests: XCTestCase {
    private var site: Site!
    private var api: Api!
    private var changes: Changes!

    override func setUp() async throws {
        TokenStore().clear()
        ViewCache().clear()
        site = try await Site()
        changes = Changes()
        api = Api(base: URL(string: site.address)!, changes: changes, booksFile: noBooks(), onSession: { _ in })
        _ = await api.open(currency: "INR")
    }

    override func tearDown() async throws {
        TokenStore().clear()
        ViewCache().clear()
        site.close()
    }

    private func refused(line: UInt = #line, _ work: () async throws -> Void) async -> ApiError {
        do {
            try await work()
        } catch let error as ApiError {
            return error
        } catch {
            XCTFail("\(error)", line: line)
        }
        XCTFail("nothing was refused", line: line)
        return ApiError(message: "")
    }

    private func add(_ name: String) async throws {
        try await api.newAccount(NewAccount(name: name, type: "assets.cash", balance: "100", statementDay: nil, dueDay: nil))
    }

    /// Has the books' file refuse all that is written from now on, as a phone with no room left does.
    private func fill(_ file: URL, _ table: String) {
        var db: OpaquePointer?
        XCTAssertEqual(sqlite3_open(file.path, &db), SQLITE_OK)
        XCTAssertEqual(sqlite3_exec(db, "CREATE TRIGGER full BEFORE INSERT ON \(table) BEGIN SELECT RAISE(ABORT, 'no room left'); END", nil, nil, nil), SQLITE_OK)
        sqlite3_close(db)
    }

    func testWithNobodySignedInWhatThePhoneHasNoRoomForIsSaid() async throws {
        let file = noBooks()
        api = Api(base: URL(string: site.address)!, changes: changes, booksFile: file, onSession: { _ in })
        _ = await api.open(currency: "INR")
        fill(file, "mark")
        let said = await refused { try await add("Axis") }
        XCTAssertEqual(said.message, "finode couldn’t save that on this phone. Free some space, then try again.")
        XCTAssertEqual(site.asked, [])
        let left = try await names()
        XCTAssertEqual(left, [])
    }

    func testWhatThePhoneHasNoRoomForGoesToTheServer() async throws {
        let file = noBooks()
        api = Api(base: URL(string: site.address)!, changes: changes, booksFile: file, onSession: { _ in })
        _ = await api.open(currency: "INR")
        site.books = try Server("household")
        _ = try await api.signIn(email: "asha@example.com", password: "secret")
        let before = try await names()
        fill(file, "waiting")
        site["POST /api/accounts/"] = (400, #"{"detail": "The limit of accounts is reached."}"#)
        let said = await refused { try await add("Axis") }
        XCTAssertEqual(said.message, "The limit of accounts is reached.")
        XCTAssertTrue(site.sent("POST /api/accounts/").contains("Axis"))
        // Nothing of it stayed on the phone, and its books are whole.
        let after = try await names()
        XCTAssertEqual(before, after)
        XCTAssertNotNil(try SqliteShelf(file: file).read())
    }

    private func names() async throws -> [String] { try await api.accounts().kinds.flatMap(\.cards).map(\.name).sorted() }
    private func theirs() -> [String] { site.books.books().accounts.map(\.name) }

    func testASignedInPhoneSendsWhatIsDoneAndKeepsItsBooksWhenSyncIsTurnedOff() async throws {
        let own = await api.ownBooks(), begun = await api.begun()
        XCTAssertTrue(own)
        XCTAssertFalse(begun)
        site.books = try Server("household")
        let both = try await api.signIn(email: " asha@example.com ", password: "secret")
        XCTAssertNil(both)
        XCTAssertTrue(site.sent("POST /api/auth/token").contains(#""asha@example.com""#))
        let ownNow = await api.ownBooks(), begunNow = await api.begun()
        XCTAssertFalse(ownNow)
        XCTAssertTrue(begunNow)
        try await add("Axis")
        let sent = try await api.sendWaiting()
        XCTAssertTrue(sent)
        XCTAssertTrue(theirs().contains("Axis"))
        let (session, saved) = try await api.sessionOrSaved()
        XCTAssertEqual(session.email, "asha@example.com")
        XCTAssertFalse(saved)

        // What was done with no network waits, and is told to the screens.
        site.gone = true
        try await add("Kotak")
        _ = await refused { try await api.sendWaiting() }
        let shown = expectation(description: "the screens are told")
        DispatchQueue.main.async { shown.fulfill() }
        await fulfillment(of: [shown], timeout: 5)
        let waiting = await MainActor.run { (changes.unsent.count, changes.stuck.count) }
        XCTAssertEqual(waiting.0, 1)
        XCTAssertEqual(waiting.1, 0)
        site.gone = false
        try await api.stopSync()
        XCTAssertNil(TokenStore().load())
        let left = try await names(), mine = await api.ownBooks()
        XCTAssertTrue(left.contains("Kotak"))
        XCTAssertTrue(mine)
        XCTAssertTrue(theirs().contains("Kotak"), "sent on the way out")
        for _ in 0..<50 where !site.asked.contains("POST /api/auth/token/sign-out") { try await Task.sleep(nanoseconds: 100_000_000) }
        XCTAssertEqual(site.sent("POST /api/auth/token/sign-out"), #"{"refresh_token":"r"}"#)
    }

    func testAChangeTheServerRefusesIsForThePersonToDecide() async throws {
        site.books = try Server("household")
        _ = try await api.signIn(email: "asha@example.com", password: "secret")
        site["POST /api/sync"] = (200, "[]")
        try await add("Axis")
        let odd = await refused { try await api.sendWaiting() }
        XCTAssertEqual(odd.message, "finode answered in a way this app doesn't understand. Please update the app.")
        // A form the server can't read is that change's own fault.
        site["POST /api/sync"] = (422, #"{"detail": "The name is too long."}"#)
        try await add("Kotak")
        try await api.sendWaiting()
        let told = expectation(description: "the screens are told")
        DispatchQueue.main.async { told.fulfill() }
        await fulfillment(of: [told], timeout: 5)
        let stuck = await MainActor.run { changes.stuck }
        XCTAssertEqual(stuck.map(\.id), stuck.map(\.key))
        XCTAssertEqual(stuck.count, 2)
        let said = await api.said(stuck[0])
        XCTAssertEqual(said?.payee, "Axis")
        site["POST /api/sync"] = nil
        try await api.decide(stuck[0], again: true)
        try await api.decide(stuck[1], again: false)
        try await api.sendWaiting()
        XCTAssertTrue(theirs().contains("Axis"))
        XCTAssertFalse(theirs().contains("Kotak"))
    }

    func testAnEntryIsReadWithWhatWasSeenOfIt() async throws {
        site.books = try Server("household")
        _ = try await api.signIn(email: "asha@example.com", password: "secret")
        let first = try await api.transactions(month: "2026-09").rows[0].id
        let read = try await api.entrySeen(first), seen = await api.seen(first)
        XCTAssertNotNil(read.seen)
        XCTAssertEqual(read.seen, seen)
        try await api.deleteEntry(first, seen: read.seen)
        try await api.sendWaiting()
        XCTAssertFalse(site.books.books().entries.contains { $0.id == first })
    }

    func testWhenBothHaveBooksOneOfTheTwoIsKept() async throws {
        try await add("Purse")
        site.books = try Server("household")
        let both = try await api.signIn(email: "asha@example.com", password: "secret")
        XCTAssertEqual(both?.phone.accounts, 1)
        await api.keepNeither()
        let stillMine = await api.ownBooks()
        XCTAssertTrue(stillMine)

        _ = try await api.signIn(email: "asha@example.com", password: "secret")
        let (name, file) = try await api.leftBehind(phones: true)
        XCTAssertTrue(name.hasPrefix("finode-backup-account-"))
        XCTAssertTrue(String(decoding: file, as: UTF8.self).contains("HDFC"))
        let (phones, _) = try await api.leftBehind(phones: false)
        XCTAssertTrue(phones.hasPrefix("finode-backup-phone-"))
        site["POST /api/restore"] = (200, Site.restored("Wrong password."))
        let wrong = await refused { try await api.keep(phones: true) }
        XCTAssertEqual(wrong.message, "Wrong password.")
        site["POST /api/restore"] = (409, #"{"detail": "Not now."}"#)
        let notNow = await refused { try await api.keep(phones: true) }
        XCTAssertEqual(notNow.message, "Not now.")
        site["POST /api/restore"] = nil
        try await api.keep(phones: true)
        XCTAssertTrue(site.sent("POST /api/restore").contains("secret"), "taking the account's place takes the password")
        XCTAssertTrue(theirs().contains("Purse"))
        XCTAssertFalse(theirs().contains("HDFC"))
        XCTAssertNotNil(TokenStore().load())
    }

    func testANewAccountIsConfirmedWithTheEmailedCode() async throws {
        let form = SignUpBody(email: "asha@example.com", password: "secret", confirmPassword: "secret", inviteCode: "", accept: true)
        let offered = await api.options()
        XCTAssertEqual(offered.signupOpen, true)
        site["POST /api/auth/token/sign-up"] = (201, #"{"signed_in": false}"#)
        let next = try await api.signUp(form)
        XCTAssertEqual(next, .signInNext)
        site["POST /api/auth/token/sign-up"] = (201, #"{"signed_in": false, "check_email": true}"#)
        let emailed = try await api.signUp(form)
        XCTAssertEqual(emailed, .codeEmailed)
        site["POST /api/auth/token/sign-up/code"] = (429, #"{"detail": "Wait a minute."}"#)
        let wait = await refused { try await api.sendSignUpCode(email: "asha@example.com") }
        XCTAssertEqual(wait.message, "Wait a minute.")
        site["POST /api/auth/token/sign-up/code"] = (202, "{}")
        try await api.sendSignUpCode(email: "asha@example.com")
        site["POST /api/auth/token/sign-up/confirm"] = (400, #"{"detail": "That code is wrong."}"#)
        let wrong = await refused { try await api.confirmSignUp(email: "asha@example.com", code: "1", password: "secret") }
        XCTAssertEqual(wrong.message, "That code is wrong.")
        site["POST /api/auth/token/sign-up/confirm"] = nil
        try await api.confirmSignUp(email: "asha@example.com", code: "123456", password: "secret")
        XCTAssertNotNil(TokenStore().load())
    }

    func testTwoStepSignInIsAskedForTurnedOnAndOff() async throws {
        site["POST /api/auth/token"] = (403, #"{"detail": {"message": "Enter the code.", "code": "code-needed", "pending": "half"}}"#)
        let first = await refused { _ = try await api.signIn(email: "asha@example.com", password: "secret") }
        XCTAssertEqual(first.pending, "half")
        _ = try await api.giveCode("123456")
        XCTAssertNotNil(TokenStore().load())
        let late = await refused { _ = try await api.giveCode("123456") }
        XCTAssertEqual(late.code, "session-ended")

        let on = try await api.twoStep()
        XCTAssertFalse(on)
        site["POST /api/auth/two-step/start"] = (200, #"{"factor_id": "f", "secret": "ABCDEFGH", "uri": "otpauth://totp/finode"}"#)
        let key = try await api.startTwoStep()
        XCTAssertEqual(key.secret, "ABCDEFGH")
        site["POST /api/auth/two-step/on"] = (200, #"{"on": true, "session": \#(Site.pair(access: "new"))}"#)
        let now = try await api.turnTwoStep(factorId: "f", code: "123456")
        XCTAssertTrue(now)
        XCTAssertTrue(TokenStore().load()!.accessToken.hasPrefix("new."), "the sign-in it came with takes the old one's place")
        site["POST /api/auth/two-step/off"] = (200, #"{"on": false}"#)
        let off = try await api.turnTwoStep(factorId: nil, code: "123456")
        XCTAssertFalse(off)
        try await api.signOutOthers()
        XCTAssertEqual(site.asked.last, "POST /api/auth/sign-out-others")
    }

    func testABackupOpensOnlyInEmptyBooks() async throws {
        try await add("Purse")
        let (_, file) = try await api.backup()
        let full = try await api.restoreFile(name: "a.json", file: file, dryRun: true)
        XCTAssertEqual(full.accounts, 1)
        XCTAssertEqual(full.errors, ["There is something in your books already. A backup opens only in empty ones."])
        let other = Api(base: URL(string: site.address)!, changes: Changes(), booksFile: noBooks(), onSession: { _ in })
        _ = await other.open(currency: "INR")
        let odd = try await other.restoreFile(name: "a.json", file: Data("{}".utf8), dryRun: true)
        XCTAssertEqual(odd.errors.count, 1)
        let found = try await other.restoreFile(name: "a.json", file: file, dryRun: true)
        XCTAssertEqual(found.errors, [])
        let nothing = try await other.accounts().kinds.flatMap(\.cards)
        XCTAssertTrue(nothing.isEmpty, "a dry run changes nothing")
        _ = try await other.restoreFile(name: "a.json", file: file, dryRun: false)
        let there = try await other.accounts().kinds.flatMap(\.cards).map(\.name)
        XCTAssertEqual(there, ["Purse"])
    }

    func testAFileThatDoesNotOpenIsNoBooks() async throws {
        // A folder stands where the file should be.
        let place = noBooks()
        try FileManager.default.createDirectory(at: place, withIntermediateDirectories: true)
        let shut = Api(base: URL(string: site.address)!, changes: Changes(), booksFile: place, onSession: { _ in })
        let opened = await shut.open(currency: "INR")
        XCTAssertFalse(opened)
    }
}
