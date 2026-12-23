import Foundation

/// A day of the calendar with no time and no zone, for the arithmetic of billing cycles and months.
struct CalendarDay: Comparable, Hashable {
    let year: Int
    let month: Int
    let day: Int

    private static let calendar: Calendar = {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "UTC")!
        return calendar
    }()

    init(year: Int, month: Int, day: Int) {
        self.year = year
        self.month = month
        self.day = day
    }

    /// "YYYY-MM-DD", or nil for anything that is not a day.
    init?(_ iso: String) {
        let parts = iso.split(separator: "-", omittingEmptySubsequences: false).map { Int($0) }
        guard iso.count == 10, parts.count == 3, let year = parts[0], let month = parts[1], let day = parts[2],
              (1...12).contains(month), day >= 1, day <= CalendarDay.length(year, month) else { return nil }
        self.init(year: year, month: month, day: day)
    }

    var iso: String { String(format: "%04d-%02d-%02d", year, month, day) }
    /// "YYYY-MM".
    var monthText: String { String(format: "%04d-%02d", year, month) }
    var firstOfMonth: CalendarDay { CalendarDay(year: year, month: month, day: 1) }
    var lastOfMonth: CalendarDay { on(31) }

    static func length(_ year: Int, _ month: Int) -> Int {
        switch month {
        case 2: return year % 4 == 0 && (year % 100 != 0 || year % 400 == 0) ? 29 : 28
        case 4, 6, 9, 11: return 30
        default: return 31
        }
    }

    /// The same month's day `day`: 31 means the last day of a shorter month.
    func on(_ day: Int) -> CalendarDay {
        CalendarDay(year: year, month: month, day: min(day, CalendarDay.length(year, month)))
    }

    /// The first of the month `count` months away.
    func months(_ count: Int) -> CalendarDay {
        let index = year * 12 + month - 1 + count
        return CalendarDay(year: index / 12, month: index % 12 + 1, day: 1)
    }

    private var date: Date { CalendarDay.calendar.date(from: DateComponents(year: year, month: month, day: day))! }

    func days(_ count: Int) -> CalendarDay {
        let moved = CalendarDay.calendar.date(byAdding: .day, value: count, to: date)!
        let parts = CalendarDay.calendar.dateComponents([.year, .month, .day], from: moved)
        return CalendarDay(year: parts.year!, month: parts.month!, day: parts.day!)
    }

    func days(until other: CalendarDay) -> Int {
        CalendarDay.calendar.dateComponents([.day], from: date, to: other.date).day!
    }

    static func < (a: CalendarDay, b: CalendarDay) -> Bool { (a.year, a.month, a.day) < (b.year, b.month, b.day) }

    /// The first of the month asked for ("YYYY-MM"), never one still to come; this month for none.
    static func month(_ asked: String?, today: CalendarDay) -> CalendarDay {
        min(asked.flatMap { CalendarDay($0 + "-01") } ?? today.firstOfMonth, today.firstOfMonth)
    }
}
