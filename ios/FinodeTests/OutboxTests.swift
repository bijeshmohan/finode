import XCTest
@testable import Finode

@MainActor
final class OutboxTests: XCTestCase {
    private func place() -> URL {
        FileManager.default.temporaryDirectory.appendingPathComponent("outbox-\(UUID().uuidString).json")
    }

    private func add(_ box: Outbox, _ title: String) {
        box.add(body: Data("{\"payee\":\"\(title)\"}".utf8), title: title, amount: "20", kind: "expense", date: "2026-12-10")
    }

    func testEntriesWaitInOrderAndSurviveARestart() {
        let file = place()
        let box = Outbox(file: file)
        box.claim("me@example.com")
        add(box, "Chai")
        add(box, "Bus")
        let again = Outbox(file: file)
        again.load()
        XCTAssertEqual(again.items.map(\.title), ["Chai", "Bus"])
        XCTAssertEqual(again.items.map(\.id), box.items.map(\.id))
        XCTAssertEqual(again.items.first?.body, box.items.first?.body)
    }

    func testEachEntryHasItsOwnKey() {
        let box = Outbox(file: place())
        add(box, "Chai")
        add(box, "Chai")
        XCTAssertEqual(Set(box.items.map(\.id)).count, 2)
    }

    func testRemoving() {
        let box = Outbox(file: place())
        add(box, "Chai")
        add(box, "Bus")
        box.remove(box.items[0].id)
        XCTAssertEqual(box.items.map(\.title), ["Bus"])
    }

    func testAnotherPersonSigningInDropsWhatWasLeft() {
        let box = Outbox(file: place())
        box.claim("me@example.com")
        add(box, "Chai")
        box.claim("me@example.com")
        XCTAssertEqual(box.items.count, 1)
        box.claim("someone@example.com")
        XCTAssertEqual(box.items.count, 0)
    }

    func testEntriesSavedBeforeAnyoneClaimedThemStay() {
        let box = Outbox(file: place())
        add(box, "Chai")
        box.claim("me@example.com")
        XCTAssertEqual(box.items.count, 1)
    }

    func testSigningOutLeavesNothing() {
        let file = place()
        let box = Outbox(file: file)
        box.claim("me@example.com")
        add(box, "Chai")
        box.clear()
        let again = Outbox(file: file)
        again.load()
        XCTAssertEqual(again.items.count, 0)
    }
}
