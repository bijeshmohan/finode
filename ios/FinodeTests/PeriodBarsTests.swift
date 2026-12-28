import XCTest
@testable import Finode

/// The months as bars (2026-12-28): which six are seen, and where the year is said.
final class PeriodBarsTests: XCTestCase {
    private let bars = PeriodBar.months((["2025-11", "2025-12"] + (1...11).map { String(format: "2026-%02d", $0) }).map { MonthBar(month: $0, amount: "250.00") }, shown: "2026-11")

    func testTheYearIsSaidUnderTheFirstInViewAndWhereAnotherStarts() {
        let window = BarWindow(bars: bars)
        func under(_ start: Double) -> [String?] {
            let seen = window.seen(start)
            return seen.map { window.year(under: $0, seen: seen, thisYear: "2026") }
        }
        XCTAssertEqual(under(0), ["2025", nil, "2026", nil, nil, nil])
        XCTAssertEqual(under(1), ["2025", "2026", nil, nil, nil, nil])
        XCTAssertEqual(under(2), [nil, nil, nil, nil, nil, nil])
    }

    func testTheBarsMoveOnlyToShowTheMonthChosen() {
        let window = BarWindow(bars: bars)
        XCTAssertEqual(window.start("2026-11", from: nil), 7) // this month and the five before it
        XCTAssertEqual(window.start("2026-03", from: 2), 2) // in view already
        XCTAssertEqual(window.start("2025-11", from: 7), 0)
        XCTAssertEqual(window.start("2026-11", from: 0), 7)
        XCTAssertEqual(window.start("2026-02", from: 7), 1)
    }

    func testFewerThanSixStandAtTheRight() {
        let few = BarWindow(bars: Array(bars.suffix(2)))
        XCTAssertEqual(few.domain, -4...2)
        XCTAssertEqual(few.start("2026-11", from: nil), -4)
        XCTAssertEqual(few.seen(-4), 0..<2)
    }

    func testTheOnlyMonthHasNoBarsUnlessAnotherIsShown() {
        let one = [MonthBar(month: "2026-11", amount: "5.00")]
        XCTAssertEqual(PeriodBar.months(one, shown: "2026-11"), [])
        XCTAssertEqual(PeriodBar.months(one, shown: "2026-02").count, 1)
    }

    func testACardsBillsAreNamedByTheirStatementsMonth() {
        let open = CycleChoice(start: "2026-10-16", end: "2026-11-15", current: true, spent: "90.00", statementBalance: nil)
        let last = CycleChoice(start: "2026-09-16", end: "2026-10-15", current: false, spent: "70.00", statementBalance: "120.00")
        XCTAssertEqual(PeriodBar.bills([open, last]).map(\.name), ["Oct", "Now"])
        XCTAssertEqual(PeriodBar.bills([open, last]).map(\.amount), ["120.00", "90.00"])
        XCTAssertEqual(PeriodBar.bills([open]), [])
    }
}
