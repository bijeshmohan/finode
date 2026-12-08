import Foundation
import UserNotifications

/// Card-bill reminders, as notifications this phone schedules itself (no push server): each time finode opens it reads
/// the to-do list and sets the mornings (9 o'clock) to remind on, replacing what it set before, so a bill paid since is
/// no longer reminded about. Off until the person turns it on in Settings.
enum BillReminders {
    static let key = "billReminders"
    private static let prefix = "bill-"

    static var enabled: Bool { UserDefaults.standard.bool(forKey: key) }

    /// Asks the phone for leave to notify; false when the person says no.
    static func ask() async -> Bool {
        (try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound, .badge])) ?? false
    }

    /// Takes away every reminder finode set.
    static func clear() async {
        let center = UNUserNotificationCenter.current()
        let ids = await center.pendingNotificationRequests().map(\.identifier).filter { $0.hasPrefix(prefix) }
        center.removePendingNotificationRequests(withIdentifiers: ids)
    }

    /// Sets the reminders again from the to-do list, or takes them away when reminders are off.
    static func refresh(api: Api, books: Books) async {
        await clear()
        guard enabled, let todo = try? await api.todo() else { return }
        let bills = todo.cardBills.map { DueBill(accountId: $0.accountId, card: $0.name, amount: $0.bill, dueDate: $0.dueDate) }
        let notes = billNotes(bills, today: books.today) { withCurrency(formatMoney($0, books.grouping), books.currency) }
        let center = UNUserNotificationCenter.current()
        for note in notes {
            guard let day = Day(note.day) else { continue }
            let content = UNMutableNotificationContent()
            content.title = note.title
            content.body = note.text
            content.sound = .default
            let when = DateComponents(year: day.year, month: day.month, day: day.day, hour: 9)
            let request = UNNotificationRequest(identifier: note.id, content: content,
                                                trigger: UNCalendarNotificationTrigger(dateMatching: when, repeats: false))
            try? await center.add(request)
        }
    }
}
