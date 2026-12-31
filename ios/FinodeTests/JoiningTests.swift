import XCTest
@testable import Finode

/// Turning sync on: the phone's books and the account's become the same ones, and nothing is lost on the way.
final class JoiningTests: XCTestCase {
    /// The account someone signs in to: `books` are what the server has.
    private final class Account: @unchecked Sendable {
        var books: Server
        /// What it has once a backup file was opened there.
        var after: Server?
        var down = false
        var restored: [(file: Data, instead: Bool)] = []
        init(_ books: Server) { self.books = books }
    }

    private let shelf = MemoryShelf()
    private var phone: Copy!

    override func setUp() async throws {
        phone = Copy(shelf: shelf, phoneDay: { CalendarDay("2026-09-10")! }, clock: { Date(timeIntervalSince1970: 1_788_000_000) },
                     fetch: { _, _ in throw ApiError(message: "nobody is signed in") }, send: { _ in throw ApiError(message: "nobody is signed in") })
        let begun = try await phone.begin(currency: "INR")
        XCTAssertTrue(begun)
    }

    private func joining(_ account: Account, who: String = "asha") -> Joining {
        Joining(who: who, phone: phone, fetch: { epoch, after in
            if account.down { throw ApiError(message: "finode is having trouble") }
            return try account.books.answer(epoch, after)
        }, restore: { file, instead in
            account.restored.append((file, instead))
            account.books = account.after!
        })
    }

    private func addAxis() async throws {
        let made = try await phone.make([.books(.addAccount(
            id: newId(), date: "2026-09-10", entryId: newId(), openingId: newId(),
            account: NewAccount(name: "Axis", type: "assets.cash", balance: "100", statementDay: nil, dueDay: nil)))])
        XCTAssertTrue(made)
    }

    private func names() async -> [String] { await phone.pages()?.ledger.rows.accounts.map(\.name) ?? [] }

    /// The books the phone's own backup makes on the server.
    private func opened() async throws -> Server {
        let there = MemoryShelf()
        let copy = Copy(shelf: there, fetch: { _, _ in throw CancellationError() }, send: { _ in throw CancellationError() })
        let kept = try await phone.backup(), file = try XCTUnwrap(kept)
        let done = try await copy.restore(file)
        XCTAssertTrue(done)
        return Server(there.stored!)
    }

    func testAnAccountWithNoBooksTakesThePhones() async throws {
        try await addAxis()
        let account = Account(try Server("new-contact"))
        account.after = try await opened()
        let both = try await joining(account).begin()
        XCTAssertNil(both)
        XCTAssertEqual(account.restored.map(\.instead), [false])
        let own = await phone.own, owner = await phone.owner
        XCTAssertFalse(own)
        XCTAssertEqual(owner, "asha")
        let here = await phone.pages()?.ledger.rows.accounts.map(\.id) ?? []
        XCTAssertEqual(Set(here), Set(account.books.books().accounts.map(\.id)), "the server's names are used from now on")
    }

    func testAPhoneWithNothingInItTakesTheAccounts() async throws {
        let account = Account(try Server())
        let both = try await joining(account).begin(), names = await names()
        XCTAssertNil(both)
        XCTAssertTrue(account.restored.isEmpty)
        XCTAssertTrue(names.contains("HDFC"))
    }

    func testBooksInBothPlacesWaitForTheContactsChoice() async throws {
        try await addAxis()
        let account = Account(try Server())
        let join = joining(account)
        let asked = try await join.begin(), both = try XCTUnwrap(asked)
        XCTAssertEqual(both.phone, BooksSize(accounts: 1, entries: 1))
        XCTAssertGreaterThan(both.account.entries, 10)
        let mine = try await join.leftBehind(phones: false), theirs = try await join.leftBehind(phones: true), own = await phone.own
        XCTAssertTrue(String(decoding: mine, as: UTF8.self).contains("Axis"))
        XCTAssertTrue(String(decoding: theirs, as: UTF8.self).contains("HDFC"))
        XCTAssertTrue(own, "nothing changed yet")

        account.after = try await opened()
        try await join.keep(phones: true)
        XCTAssertEqual(account.restored.map(\.instead), [true])
        let kept = await names()
        XCTAssertTrue(kept.contains("Axis"))
        XCTAssertFalse(kept.contains("HDFC"))

        // Off again: the books stay, and signing in later finds the same ones and asks nothing.
        let parted = try await phone.part(), still = await names(), alone = await phone.own
        XCTAssertEqual([parted, alone], [true, true])
        XCTAssertTrue(still.contains("Axis"))
        let again = try await joining(account).begin()
        XCTAssertNil(again)
        XCTAssertEqual(account.restored.count, 1)
    }

    func testTheAccountsBooksTakeThePlaceOfThePhones() async throws {
        try await addAxis()
        let join = joining(Account(try Server()))
        _ = try await join.begin()
        try await join.keep(phones: false)
        let names = await names()
        XCTAssertFalse(names.contains("Axis"))
        XCTAssertTrue(names.contains("HDFC"))
    }

    func testAShelfThatOnlyPassesBooksOnKeepsNothing() throws {
        let shelf = Passing()
        try shelf.own("asha")
        try shelf.write(Change(mark: Mark(epoch: "one", revision: 1, today: "2026-09-10", phoneDay: "2026-09-10"), startOver: true, rows: [], deleted: []), waiting: [])
        XCTAssertEqual(shelf.stored?.mark.epoch, "one")
        XCTAssertNil(try shelf.read())
        XCTAssertNil(try shelf.owner())
        XCTAssertEqual(try shelf.waiting(), [])
        try shelf.drop()
        XCTAssertNil(shelf.stored)
        try shelf.write(Change(mark: Mark(epoch: "two", revision: 1, today: "2026-09-10", phoneDay: "2026-09-10"), startOver: true, rows: [], deleted: []), waiting: [])
        shelf.clear()
        XCTAssertNil(shelf.stored)
    }

    func testAServerThatFailsLeavesThePhoneAsItWas() async throws {
        try await addAxis()
        let account = Account(try Server())
        account.down = true
        do {
            _ = try await joining(account).begin()
            XCTFail("the server is down")
        } catch is ApiError {}
        let own = await phone.own, names = await names()
        XCTAssertTrue(own)
        XCTAssertTrue(names.contains("Axis"))
    }

    /// The sign-in ran out: the books and what waits stay for the same person, and nothing is read again.
    func testSigningInAgainKeepsWhatWaits() async throws {
        let account = Account(try Server())
        _ = try await joining(account).begin()
        try await addAxis()
        account.down = true
        let both = try await joining(account).begin(), waiting = await phone.waiting
        XCTAssertNil(both)
        XCTAssertEqual(waiting.count, 1)
    }
}
