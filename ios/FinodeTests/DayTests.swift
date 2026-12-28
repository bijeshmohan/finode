import XCTest
@testable import Finode

/// finode stays open for days: what was "Today" is "Yesterday" once the day has moved on.
final class DayTests: XCTestCase {
    func testAnotherDayMovesTheHeadingsOn() throws {
        let sunday = Books(today: "2026-12-27", currency: "INR")
        XCTAssertEqual(friendlyDate("2026-12-27", today: sunday.today), "Today")
        let monday = try XCTUnwrap(sunday.on("2026-12-28"))
        XCTAssertEqual(friendlyDate("2026-12-27", today: monday.today), "Yesterday")
        XCTAssertEqual(friendlyDate("2026-12-26", today: monday.today), "Sat, 26 Dec")
        XCTAssertEqual(monday.currency, "INR")
    }

    func testTheSameDayChangesNothing() {
        XCTAssertNil(Books(today: "2026-12-27", currency: "INR").on("2026-12-27"))
    }
}
