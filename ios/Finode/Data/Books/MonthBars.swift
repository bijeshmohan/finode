import Foundation

/// Each month's figure, oldest first, a month with nothing in it included: what its days came to or, `running`, what they
/// left. A day still to come is not counted. With only one month there is nowhere to go: no bars
/// (services/pages/month_bars.py).
func monthBars(_ figures: [(day: String, amount: Decimal)], today: CalendarDay, running: Bool = false) -> [MonthBar] {
    var totals: [String: Decimal] = [:]
    for (day, amount) in figures where day <= today.iso { totals[String(day.prefix(7)), default: 0] += amount }
    guard let first = totals.keys.min(), var month = CalendarDay(first + "-01") else { return [] }
    var bars: [MonthBar] = []
    var held = Decimal(0)
    while month <= today {
        let came = totals[month.monthText] ?? 0
        held += came
        bars.append(MonthBar(month: month.monthText, amount: amountText(running ? held : came)))
        month = month.months(1)
    }
    return bars.count > 1 ? bars : []
}
