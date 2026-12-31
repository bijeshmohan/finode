import XCTest
@testable import Finode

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

    func testTheServersNextDayMovesTheBooksOnWithNothingChangedInThem() async throws {
        let copy = server.copy(shelf)
        try await copy.sync()
        let before = try said(await copy.pages())
        server.today = "2026-09-11"
        server.now += 60
        try await copy.sync()
        XCTAssertEqual(shelf.stored?.mark.today, "2026-09-11")
        let after = try said(await copy.pages())
        XCTAssertEqual(before, after)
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
        try SqliteShelf(file: file).write(Change(mark: mark(1), startOver: true, rows: [row("a"), row("b")], deleted: []), waiting: [])
        try SqliteShelf(file: file).write(Change(mark: mark(2), startOver: false, rows: [row("a", "{}"), row("c")],
                                                 deleted: [RowKey(table: "accounts", key: "b"), RowKey(table: "tags", key: "none")]), waiting: [])
        let stored = try XCTUnwrap(SqliteShelf(file: file).read())
        XCTAssertEqual(stored.mark, mark(2))
        XCTAssertEqual(stored.rows.sorted { $0.key < $1.key }, [row("a", "{}"), row("c")])
        let shelf = SqliteShelf(file: file)
        try shelf.write(Change(mark: mark(3), startOver: true, rows: [row("z")], deleted: []), waiting: [])
        XCTAssertEqual(try shelf.read()?.rows, [row("z")])
        shelf.clear()
        XCTAssertNil(try shelf.read())
    }

    func testWhatWaitsIsWrittenWithTheCopyAndOutlivesIt() throws {
        let file = FileManager.default.temporaryDirectory.appendingPathComponent("\(UUID().uuidString)/books.db")
        defer { try? FileManager.default.removeItem(at: file.deletingLastPathComponent()) }
        let shelf = SqliteShelf(file: file)
        let form = EntryForm(kind: "expense", date: "2026-09-10", payee: "It's ₹", comment: nil,
                             rows: [EntryRow(choice: "food", side: "debit", amount: "10", postedOn: "2026-09-11")], tags: ["goa"], relatedId: "x")
        let made = Date(timeIntervalSince1970: 1_789_000_000.123)
        let waiting = [
            Waiting(key: "one", action: .delete(id: "a", basedOn: 7), made: made, today: "2026-09-10", stuck: Stuck(reason: "it is closed")),
            Waiting(key: "two", action: .change(id: "b", basedOn: 8, form: form), made: made, today: "2026-09-10", saved: 9),
            Waiting(key: "three", action: .move(id: "c", move: MoveForm(date: "2026-09-10", toEnvelopeId: "home", amount: "10")), made: made, today: "2026-09-10"),
        ]
        try shelf.own("ada")
        let mark = Mark(epoch: "one", revision: 1, today: "2026-09-10", phoneDay: "2026-09-10")
        try shelf.write(Change(mark: mark, startOver: true, rows: [StoredRow(table: "accounts", key: "a", body: "{}")], deleted: []), waiting: waiting)
        XCTAssertEqual(try SqliteShelf(file: file).waiting(), waiting)
        try shelf.drop()
        XCTAssertNil(try SqliteShelf(file: file).read())
        XCTAssertEqual(try SqliteShelf(file: file).waiting(), waiting)
        try shelf.write(nil, waiting: Array(waiting.dropFirst()))
        XCTAssertEqual(try SqliteShelf(file: file).waiting(), Array(waiting.dropFirst()))
        XCTAssertEqual(try SqliteShelf(file: file).owner(), "ada")
        shelf.clear()
        XCTAssertEqual(try SqliteShelf(file: file).waiting(), [])
        XCTAssertNil(try SqliteShelf(file: file).owner())
    }

    /// Until 2026-12-27 a contact was called a person: what such an app wrote down is still read, and sent, after it is updated.
    func testWhatWaitedWhenAContactWasCalledAPersonIsNotLost() throws {
        func read(_ action: String) throws -> Action {
            try Waiting.read(Data(#"{"key":"one","made":788000000.123,"today":"2026-12-27","action":\#(action)}"#.utf8)).action
        }
        XCTAssertEqual(try read(#"{"do":"add_person","id":"a","person":{"name":"Asha"}}"#), .contacts(.add(id: "a", contact: NewContact(name: "Asha"))))
        XCTAssertEqual(try read(#"{"do":"change_person","id":"a","change":{"phone":"98"}}"#), .contacts(.change(id: "a", change: ContactChange(phone: "98"))))
        XCTAssertEqual(try read(#"{"do":"archive_person","id":"a"}"#), .contacts(.archive(id: "a")))
        XCTAssertEqual(try read(#"{"do":"restore_person","id":"a"}"#), .contacts(.restore(id: "a")))
        XCTAssertEqual(try read(#"{"do":"remove_person","id":"a"}"#), .contacts(.remove(id: "a")))
        let settled = try read(#"{"do":"settle","id":"s","person_id":"a","settlement":{"direction":"sent","amount":"5","date":"2026-12-27","account_id":"b"}}"#)
        guard case .contacts(.settle(_, let who, _)) = settled else { return XCTFail("not a settlement") }
        XCTAssertEqual(who, "a")
        let form = EntryForm(kind: "expense", date: "2026-12-27", payee: "Dinner", comment: nil, rows: [], tags: [],
                             share: Share(kind: "expense", method: "equal", contacts: [ShareContact(contactId: "a")]))
        let now = Waiting(key: "one", action: .record(id: "r", form: form), made: Date(timeIntervalSinceReferenceDate: 788_000_000.123), today: "2026-12-27")
        let then = String(decoding: try Api.encoder.encode(now), as: UTF8.self).replacingOccurrences(of: "\"contacts\"", with: "\"people\"")
        XCTAssertTrue(then.contains("people"))
        XCTAssertEqual(try Waiting.read(Data(then.utf8)), now)
    }

    func testADamagedFileIsStartedAgain() throws {
        let file = FileManager.default.temporaryDirectory.appendingPathComponent("\(UUID().uuidString)/books.db")
        defer { try? FileManager.default.removeItem(at: file.deletingLastPathComponent()) }
        try FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        try Data(repeating: 7, count: 5000).write(to: file)
        let shelf = SqliteShelf(file: file)
        XCTAssertEqual(try shelf.waiting(), [])
        XCTAssertNil(try shelf.read())
    }
}
