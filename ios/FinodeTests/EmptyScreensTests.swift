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

    /// An account's, a category's or an envelope's month, and a card's cycle, with nothing in it (2026-12-27).
    func testAPagesQuietMonthSaysWhenTheNearestWas() {
        let now = EmptyPeriod(month: "2026-12", nearest: "2026-11-25", today: today)
        XCTAssertEqual(now.title, "Nothing in December")
        XCTAssertEqual(now.text, "The last transaction was on 25 November.")
        XCTAssertEqual(now.there, "November")
        let past = EmptyPeriod(month: "2026-09", nearest: "2025-08-02", today: today, noun: "entry")
        XCTAssertEqual(past.text, "The last one before it was on 2 August 2025.")
        XCTAssertEqual(past.there, "August 2025")
        XCTAssertEqual(EmptyPeriod(month: "2025-03", nearest: "2025-08-02", today: today, noun: "entry").text,
                       "The first entry was on 2 August 2025.")
    }

    func testACardsQuietCycleLeadsToTheCycleOfTheNearestDay() {
        let before = CycleChoice(start: "2026-10-16", end: "2026-11-15", current: false, spent: "10.00", statementBalance: "10.00")
        func cycle(_ cycles: [CycleChoice]) -> CardCycle {
            CardCycle(start: "2026-12-16", end: "2027-01-15", current: true, latestStatement: false, spent: "0.00", paid: "0.00",
                      statementBalance: nil, dueDate: nil, previous: nil, next: nil, cycles: cycles)
        }
        let quiet = EmptyPeriod(cycle: cycle([before]), nearest: "2026-11-02", today: today)
        XCTAssertEqual(quiet.title, "Nothing in this cycle yet")
        XCTAssertEqual(quiet.text, "The last transaction was on 2 November.")
        XCTAssertEqual(quiet.there, cycleLabel("2026-10-16", "2026-11-15", current: false, today: today))
        XCTAssertNil(EmptyPeriod(cycle: cycle([]), nearest: "2026-11-02", today: today).there)
    }

    func testTheNearestDayIsBeforeTheStretchElseAfterItUpToToday() {
        let days = ["2020-03-09", "2020-03-21", "2020-07-02", "2030-01-01"]
        XCTAssertEqual(nearestDay(days, "2020-05-01", "2020-05-31", today: today), "2020-03-21")
        XCTAssertEqual(nearestDay(days, "2020-01-01", "2020-01-31", today: today), "2020-03-09")
        XCTAssertNil(nearestDay(days, "2020-03-01", "2020-03-31", today: today))
        XCTAssertNil(nearestDay(["2030-01-01"], "2020-05-01", "2020-05-31", today: today))
    }

    func testAnEmptyStretchIsNamedAloneUnderTheTitle() {
        XCTAssertEqual(periodLine("December", 0, "entry", "entries", ""), "December")
        XCTAssertEqual(periodLine("December", 2, "entry", "entries", "closed"), "December · 2 entries · closed")
    }

    func testATagsQuietMonthLeadsToWhereItWasUsed() {
        let trip = AppliedFilter(key: "tag", label: "Tag", name: "goa-trip")
        let now = EmptyMonth(month("2026-12", nearest: "2026-11-25", applied: [trip]), today: today, tag: "goa-trip")
        XCTAssertEqual(now.title, "Nothing in December")
        XCTAssertEqual(now.text, "The last goa-trip transaction was on 25 November.")
        XCTAssertEqual(now.way, .month("2026-11"))
    }

    func testTheFirstEnvelopeSaysWhatBecomesOfTheMoney() {
        XCTAssertEqual(firstEnvelope("₹3,000", out: true, spent: true), "Make one for what this was spent on, and the ₹3,000 comes out of it.")
        XCTAssertEqual(firstEnvelope("₹3,000", out: true, spent: false), "Make one, and the ₹3,000 comes out of it.")
        XCTAssertEqual(firstEnvelope("₹3,000", out: false, spent: false), "Make one, and the ₹3,000 goes into it.")
    }

    @MainActor
    func testTheWidgetHasNoZeroBeforeABudget() {
        func widget(budget: Bool, spent: String) -> WidgetSnapshot {
            let glance = Glance(hasBudget: budget, left: "18240", spent: spent, of: "0", percent: 0, pace: 40)
            return WidgetFeed.snapshot(HomeView(month: "2026-12", spent: spent, glance: glance), coming: [], books: Books(today: today, currency: "INR"))
        }
        let nothing = widget(budget: false, spent: "0.00")
        XCTAssertEqual([nothing.label, nothing.figure, nothing.hint], ["Left to spend", "No budget yet", "Fill an envelope to see what is left."])
        let spent = widget(budget: false, spent: "500.00")
        XCTAssertEqual([spent.label, spent.figure, spent.hint], ["Spent", "₹500", nil])
        XCTAssertEqual([widget(budget: true, spent: "0").figure, widget(budget: true, spent: "0").hint], ["₹18,240", nil])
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
