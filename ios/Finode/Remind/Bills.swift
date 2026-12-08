import Foundation

// What a card-bill reminder says and on which mornings. The server works out every bill and its due day
// (/api/views/todo); this only words the ones near enough to remind about.

/// A bill as the to-do list has it: the card, what is due, and its due day.
struct DueBill: Equatable {
    let accountId: String
    let card: String
    let amount: String
    let dueDate: String
}

/// One reminder: the morning it shows (`day`), and what it says.
struct BillNote: Equatable {
    let id: String
    let day: String
    let title: String
    let text: String
}

/// The reminders from `today` on: each bill on the two mornings before it is due and on its due day; a bill already
/// overdue on the next morning. `money` formats the amount.
func billNotes(_ bills: [DueBill], today: String, money: (String) -> String) -> [BillNote] {
    guard let now = Day(today) else { return [] }
    var notes: [BillNote] = []
    for bill in bills {
        guard let due = Day(bill.dueDate) else { continue }
        let text = "\(money(bill.amount)) to pay. Open finode to pay it."
        if due.date < now.date {
            let day = now.adding(days: 1)
            notes.append(BillNote(id: "bill-\(bill.accountId)-\(day.iso)", day: day.iso, title: "The \(bill.card) bill is overdue", text: text))
            continue
        }
        for before in [2, 1, 0] {
            let day = due.adding(days: -before)
            if day.date < now.date { continue }
            let when = before == 0 ? "due today" : before == 1 ? "due tomorrow" : "due in \(before) days"
            notes.append(BillNote(id: "bill-\(bill.accountId)-\(day.iso)", day: day.iso, title: "The \(bill.card) bill is \(when)", text: text))
        }
    }
    return notes
}
