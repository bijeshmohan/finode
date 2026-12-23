import XCTest
@testable import Finode

/// A shelf that is only memory: written whole or not at all, like the file.
private final class MemoryShelf: Shelf, @unchecked Sendable {
    var stored: Stored?
    func read() -> Stored? { stored }
    func clear() { stored = nil }
    func write(_ change: Change) {
        var rows: [RowKey: StoredRow] = [:]
        for row in (change.startOver ? [] : stored!.rows) + change.rows { rows[RowKey(table: row.table, key: row.key)] = row }
        for key in change.deleted { rows[key] = nil }
        stored = Stored(mark: change.mark, rows: Array(rows.values))
    }
}

/// The server's side of the feed over a worked example's rows, as docs/developer/reference/sync.md describes it.
private final class Server: @unchecked Sendable {
    var epoch = "one"
    var asked = 0
    var failAt = -1
    var lying = false
    var day = CalendarDay("2026-09-10")!
    var now = Date(timeIntervalSince1970: 0)
    private var latest = 0
    private var rows: [RowKey: (revision: Int, row: StoredRow?)] = [:]

    init() throws { workedRows(try workedExample("household")).forEach(put) }

    func put(_ row: StoredRow) {
        latest += 1
        rows[RowKey(table: row.table, key: row.key)] = (latest, row)
    }

    func delete(_ row: StoredRow) {
        latest += 1
        rows[RowKey(table: row.table, key: row.key)] = (latest, nil)
    }

    func all(_ table: String) -> [StoredRow] { rows.values.compactMap(\.row).filter { $0.table == table }.sorted { $0.key < $1.key } }

    static func values(_ row: StoredRow) -> [String: Any] {
        try! JSONSerialization.jsonObject(with: Data(row.body.utf8)) as! [String: Any]
    }

    private func sums(_ table: String, _ of: String) -> [String: String] {
        var found: [String: Decimal] = [:]
        for row in all(table).map(Server.values) {
            let amount = amountValue(row["amount"] as! String)
            found[row[of] as! String, default: 0] += row["side"] as? String == "credit" ? -amount : amount
        }
        return found.mapValues(amountText)
    }

    func answer(_ epoch: String?, _ after: Int) throws -> SyncPage {
        asked += 1
        if asked - 1 == failAt { throw ApiError(message: "no network", offline: true) }
        let reset = epoch != nil && epoch != self.epoch
        let from = epoch == nil || reset ? 0 : after
        let due = rows.filter { $0.value.revision > from }.sorted { $0.value.revision < $1.value.revision }
        let some = due.prefix(40)
        let more = due.count > some.count
        let totals = lying ? SyncTotals(accounts: ["nobody": "1.00"])
            : SyncTotals(accounts: sums("postings", "account_id"), envelopes: sums("legs", "envelope_id"))
        return SyncPage(epoch: self.epoch, revision: some.last?.value.revision ?? from, reset: reset, more: more,
                        today: "2026-09-10", rows: some.compactMap(\.value.row),
                        deleted: some.filter { $0.value.row == nil }.map(\.key), totals: more ? nil : totals)
    }

    func copy(_ shelf: Shelf, before: @escaping @Sendable () async -> Void = {}) -> Copy {
        Copy(shelf: shelf, phoneDay: { self.day }, clock: { self.now }) { epoch, after in
            await before()
            return try self.answer(epoch, after)
        }
    }
}

final class CopyTests: XCTestCase {
    private var server: Server!
    private var shelf: MemoryShelf!

    override func setUpWithError() throws {
        server = try Server()
        shelf = MemoryShelf()
    }

    private func said(_ pages: BookPages?) throws -> String {
        let pages = try XCTUnwrap(pages)
        var text = ""
        dump(pages.accounts.accounts(), to: &text)
        dump(pages.lists.transactions(), to: &text)
        return text
    }

    /// The copy, in memory and read again from the shelf, shows what a phone that downloads everything now would.
    private func assertAsFresh(_ copy: Copy) async throws {
        let fresh = server.copy(MemoryShelf())
        try await fresh.sync()
        let expected = try said(await fresh.pages())
        let inMemory = try said(await copy.pages())
        XCTAssertEqual(expected, inMemory)
        let fromTheShelf = try said(await server.copy(shelf).pages())
        XCTAssertEqual(expected, fromTheShelf)
    }

    func testTheFirstDownloadComesInPagesAndIsKept() async throws {
        let copy = server.copy(shelf)
        let none = await copy.pages()
        XCTAssertNil(none)
        try await copy.sync()
        XCTAssertGreaterThan(server.asked, 2)
        try await assertAsFresh(copy)
    }

    func testAChangeAndADeleteArriveOnTheirOwn() async throws {
        let copy = server.copy(shelf)
        try await copy.sync()
        let before = server.asked
        var entry = Server.values(server.all("transactions").first { Server.values($0)["payee"] as? String == "DMart" }!)
        entry["payee"] = "Renamed"
        server.put(StoredRow(table: "transactions", row: entry)!)
        let gone = server.all("transactions").first { Server.values($0)["payee"] as? String == "Milk" }!
        let id = Server.values(gone)["id"] as! String
        let moves = server.all("moves").filter { Server.values($0)["transaction_id"] as? String == id }
        let moveIds = moves.map { Server.values($0)["id"] as! String }
        server.delete(gone)
        server.all("postings").filter { Server.values($0)["transaction_id"] as? String == id }.forEach(server.delete)
        server.all("legs").filter { moveIds.contains(Server.values($0)["move_id"] as! String) }.forEach(server.delete)
        moves.forEach(server.delete)
        try await copy.sync()
        XCTAssertEqual(server.asked, before + 1)
        let payees = await copy.pages()!.lists.filters().merchants
        XCTAssertTrue(payees.contains("Renamed") && !payees.contains("Milk"))
        try await assertAsFresh(copy)
    }

    func testADownloadCutOffShowsNothingAndCarriesOnFromWhereItStopped() async throws {
        let whole = try Server()
        try await whole.copy(MemoryShelf()).sync()
        let copy = server.copy(shelf)
        server.failAt = 2
        do {
            try await copy.sync()
            XCTFail("the network was gone")
        } catch let error as ApiError { XCTAssertTrue(error.offline) }
        let none = await copy.pages()
        XCTAssertNil(none)
        XCTAssertNil(shelf.stored)
        try await copy.sync()
        XCTAssertEqual(server.asked, whole.asked + 1, "two pages had arrived, one call failed")
        try await assertAsFresh(copy)
    }

    func testBooksThatStartAgainReplaceTheCopy() async throws {
        let copy = server.copy(shelf)
        try await copy.sync()
        server.all("tags").forEach(server.delete)
        server.epoch = "two"
        try await copy.sync()
        XCTAssertEqual(shelf.stored?.mark.epoch, "two")
        XCTAssertFalse(shelf.stored!.rows.contains { $0.table == "tags" })
        try await assertAsFresh(copy)
    }

    func testACopyThatWentWrongIsDownloadedAgain() async throws {
        try await server.copy(shelf).sync()
        // A line goes missing on the phone.
        var rows = shelf.stored!.rows
        rows.remove(at: rows.firstIndex { $0.table == "postings" }!)
        shelf.stored = Stored(mark: shelf.stored!.mark, rows: rows)
        let copy = server.copy(shelf)
        try await copy.sync()
        try await assertAsFresh(copy)
    }

    func testBooksTheServerItselfDoesNotVouchForAreNotShown() async throws {
        server.lying = true
        let copy = server.copy(shelf)
        try await copy.sync()
        let none = await copy.pages()
        XCTAssertNil(none)
        let asked = server.asked
        try await copy.freshen()
        XCTAssertEqual(server.asked, asked)
    }

    func testAPageAsksAgainOnlyAfterAWhileOrAChangeFromThisPhone() async throws {
        let copy = server.copy(shelf)
        try await copy.freshen()
        let asked = server.asked
        try await copy.freshen()
        XCTAssertEqual(server.asked, asked)
        await copy.touch()
        try await copy.freshen()
        XCTAssertEqual(server.asked, asked + 1)
        server.now += 31
        try await copy.freshen()
        XCTAssertEqual(server.asked, asked + 2)
    }

    func testWithNoNetworkTheCopyStillAnswersAndTheDayMovesOn() async throws {
        let copy = server.copy(shelf)
        try await copy.sync()
        server.failAt = server.asked
        server.day = server.day.days(3)
        server.now += 60
        try await copy.freshen()
        let today = await copy.pages()?.today.iso
        XCTAssertEqual(today, "2026-09-13")
    }

    func testAPageOpensWhileASyncWaitsAndASignOutLeavesNothingBehind() async throws {
        try await server.copy(shelf).sync()
        let (gate, open) = AsyncStream<Void>.makeStream()
        let (reached, arrive) = AsyncStream<Void>.makeStream()
        let copy = server.copy(shelf) {
            arrive.finish()
            for await _ in gate {}
        }
        server.put(server.all("tags")[0])
        let sync = Task { try await copy.sync() }
        for await _ in reached {}
        let meanwhile = await copy.pages()
        XCTAssertNotNil(meanwhile)
        await copy.forget()
        open.finish()
        try await sync.value
        let none = await copy.pages()
        XCTAssertNil(none)
        XCTAssertNil(shelf.stored)
    }

    func testTheFileKeepsWhatWasWrittenAcrossLaunches() throws {
        let file = FileManager.default.temporaryDirectory.appendingPathComponent("\(UUID().uuidString)/books.db")
        defer { try? FileManager.default.removeItem(at: file.deletingLastPathComponent()) }
        func row(_ id: String, _ body: String = "{\"name\":\"It's ₹\"}") -> StoredRow { StoredRow(table: "accounts", key: id, body: body) }
        func mark(_ revision: Int) -> Mark { Mark(epoch: "one", revision: revision, today: "2026-09-10", phoneDay: "2026-09-11") }
        XCTAssertNil(try SqliteShelf(file: file).read())
        try SqliteShelf(file: file).write(Change(mark: mark(1), startOver: true, rows: [row("a"), row("b")], deleted: []))
        try SqliteShelf(file: file).write(Change(mark: mark(2), startOver: false, rows: [row("a", "{}"), row("c")],
                                                 deleted: [RowKey(table: "accounts", key: "b"), RowKey(table: "tags", key: "none")]))
        let stored = try XCTUnwrap(SqliteShelf(file: file).read())
        XCTAssertEqual(stored.mark, mark(2))
        XCTAssertEqual(stored.rows.sorted { $0.key < $1.key }, [row("a", "{}"), row("c")])
        let shelf = SqliteShelf(file: file)
        try shelf.write(Change(mark: mark(3), startOver: true, rows: [row("z")], deleted: []))
        XCTAssertEqual(try shelf.read()?.rows, [row("z")])
        shelf.clear()
        XCTAssertNil(try shelf.read())
    }
}
