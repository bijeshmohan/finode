import Foundation

/// As many bars as are seen at a time, and the fewest there are once there is an entry (a card's bills too).
let leastBars = 6

/// Each month's figure, oldest first, a month with nothing in it included: what its days came to or, `running`, what they
/// left. At least six once there is one. A day still to come is not counted (services/pages/month_bars.py).
func monthBars(_ figures: [(day: String, amount: Decimal)], today: CalendarDay, running: Bool = false) -> [MonthBar] {
    var totals: [String: Decimal] = [:]
    for (day, amount) in figures where day <= today.iso { totals[String(day.prefix(7)), default: 0] += amount }
    guard let first = totals.keys.min(), let oldest = CalendarDay(first + "-01") else { return [] }
    var month = min(oldest, today.months(1 - leastBars))
    var bars: [MonthBar] = []
    var held = Decimal(0)
    while month <= today {
        let came = totals[month.monthText] ?? 0
        held += came
        bars.append(MonthBar(month: month.monthText, amount: amountText(running ? held : came)))
        month = month.months(1)
    }
    return bars
}
