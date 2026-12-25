import Foundation

// Days in the app's words. `today` always comes from the server (/api/auth/session, in FINODE_TIMEZONE), never the
// phone's clock; days are worked on as numbers in UTC so the phone's time zone cannot move one.

private let months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
private let weekdays = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
private let monthNames = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

private let utc: Calendar = {
    var c = Calendar(identifier: .gregorian)
    c.timeZone = TimeZone(identifier: "UTC")!
    return c
}()

struct Day: Equatable {
    let year: Int, month: Int, day: Int

    init?(_ iso: String) {
        let parts = iso.split(separator: "-").compactMap { Int($0) }
        guard parts.count == 3 else { return nil }
        year = parts[0]; month = parts[1]; day = parts[2]
    }

    init(_ date: Date) {
        let c = utc.dateComponents([.year, .month, .day], from: date)
        year = c.year!; month = c.month!; day = c.day!
    }

    /// The day the phone's own calendar shows for `date` (what a date picker means).
    init(local date: Date) {
        let c = Calendar.current.dateComponents([.year, .month, .day], from: date)
        year = c.year!; month = c.month!; day = c.day!
    }

    /// Midnight of this day on the phone's own calendar, for a date picker.
    var localDate: Date { Calendar.current.date(from: DateComponents(year: year, month: month, day: day))! }

    var date: Date { utc.date(from: DateComponents(year: year, month: month, day: day))! }
    var iso: String { String(format: "%04d-%02d-%02d", year, month, day) }
    var weekday: String { weekdays[utc.component(.weekday, from: date) - 1] }
    var monthShort: String { months[month - 1] }
    func adding(days: Int) -> Day { Day(utc.date(byAdding: .day, value: days, to: date)!) }
}

/// Today / Yesterday / Mon, 28 Sep / 28 Sep 2025.
func friendlyDate(_ iso: String, today: String) -> String {
    guard let d = Day(iso), let t = Day(today) else { return iso }
    if d == t { return "Today" }
    if d == t.adding(days: -1) { return "Yesterday" }
    return d.year == t.year ? "\(d.weekday), \(d.day) \(d.monthShort)" : "\(d.day) \(d.monthShort) \(d.year)"
}

/// 1 Nov / 1 Nov 2027.
func shortDate(_ iso: String, today: String) -> String {
    guard let d = Day(iso), let t = Day(today) else { return iso }
    let text = "\(d.day) \(d.monthShort)"
    return d.year == t.year ? text : "\(text) \(d.year)"
}

/// 25 November / 25 November 2025: a day in a sentence.
func longDate(_ iso: String, today: String) -> String {
    guard let d = Day(iso), let t = Day(today) else { return iso }
    let text = "\(d.day) \(monthName(iso))"
    return d.year == t.year ? text : "\(text) \(d.year)"
}

/// The Add screen's date chip: Today, 13 Nov / Wed, 21 Oct / 21 Oct 2025.
func dateChip(_ iso: String, today: String) -> String {
    guard let d = Day(iso), let t = Day(today) else { return iso }
    if d == t { return "Today, \(d.day) \(d.monthShort)" }
    return d.year == t.year ? "\(d.weekday), \(d.day) \(d.monthShort)" : "\(d.day) \(d.monthShort) \(d.year)"
}

/// "2026-12" is "December".
func monthName(_ month: String) -> String {
    let parts = month.split(separator: "-")
    guard parts.count >= 2, let m = Int(parts[1]), (1...12).contains(m) else { return month }
    return monthNames[m - 1]
}

