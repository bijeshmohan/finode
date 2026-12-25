import XCTest
@testable import Finode

/// What an empty screen says and where it leads (2026-12-25; docs/developer/reference/ui-look.md, "Empty screens").
final class EmptyScreensTests: XCTestCase {
    private let today = "2026-12-25"

    private func month(_ month: String, nearest: String? = nil, applied: [AppliedFilter] = []) -> TransactionsView {
        TransactionsView(month: month, isCurrent: month == "2026-12", rows: [], total: 0, summary: nil, upcoming: [], upcomingTotal: nil,
                         applied: applied, nearest: nearest)
    }

    func testAMonthWithNothingLeadsToTheNearestThatHasSomething() {
        let now = EmptyMonth(month("2026-12", nearest: "2026-11-25"), today: today)
        XCTAssertEqual(now.title, "Nothing in December")
        XCTAssertEqual(now.text, "Your last transaction was on 25 November.")
        XCTAssertEqual(now.way, .month("2026-11"))
        XCTAssertEqual(EmptyMonth(month("2026-09", nearest: "2025-08-02"), today: today).text, "The last one before it was on 2 August 2025.")
        let early = EmptyMonth(month("2025-03", nearest: "2025-08-02"), today: today)
        XCTAssertEqual(early.title, "Nothing in March 2025")
        XCTAssertEqual(early.text, "Your first transaction was on 2 August 2025.")
    }

    func testNothingRecordedAtAllAsksForTheFirst() {
        let none = EmptyMonth(month("2026-12"), today: today)
        XCTAssertEqual(none.title, "No transactions yet")
        XCTAssertEqual(none.way, .record)
    }

    func testAFilterThatFindsNothingIsNamed() {
        let dmart = AppliedFilter(key: "merchant", label: "Merchant", name: "DMart")
        let trip = AppliedFilter(key: "tag", label: "Tag", name: "goa-trip")
        let one = EmptyMonth(month("2026-12", applied: [dmart]), today: today)
        XCTAssertEqual(one.title, "No DMart in December")
        XCTAssertEqual(one.way, .clear(many: false))
        let two = EmptyMonth(month("2026-12", applied: [dmart, trip]), today: today)
        XCTAssertEqual(two.title, "Nothing matches in December")
        XCTAssertEqual(two.way, .clear(many: true))
        // A tag's own page stays on its tag.
        XCTAssertEqual(EmptyMonth(month("2026-12", applied: [trip]), today: today, tag: "goa-trip").way, .none)
    }
}
