import Foundation

// How a month and a card's billing cycle are named. They are chosen on the months' bars (PeriodBars).

/// "December", with the year when it is not this year's: "March 2025".
func monthLabel(_ month: String, thisMonth: String) -> String {
    monthName(month) + (month.prefix(4) != thisMonth.prefix(4) ? " \(month.prefix(4))" : "")
}

/// "December · 7 transactions · ₹7,250 spent": the quiet line under the title of a page that shows a month or a cycle.
/// With nothing in it only "December": the page itself says so.
func periodLine(_ period: String, _ count: Int, _ one: String, _ many: String, _ more: String...) -> String {
    ([period, count == 0 ? "" : "\(count) \(count == 1 ? one : many)"] + more).filter { !$0.isEmpty }.joined(separator: " · ")
}

/// "2 Nov – 1 Dec", and "16 Nov – Today" for the cycle still open.
func cycleLabel(_ start: String, _ end: String, current: Bool, today: String) -> String {
    "\(shortDate(start, today: today)) – " + (current ? "Today" : shortDate(end, today: today))
}
