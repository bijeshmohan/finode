import Foundation

// A bill or an income shared with people, as the Add screen builds it. The server works out every share and what is
// owed; this only says what is still missing before it is asked. A bill is always one you paid (2026-12-22): who else
// paid is not asked, and its account is the page's own "Paid from".

/// How a bill is shared: equally, or by each one's amount, percentage or number of shares.
enum SplitMethod: String, CaseIterable, Identifiable {
    case equal, exact, percentage, shares
    var id: String { rawValue }
    var label: String {
        switch self {
        case .equal: return "Equally"
        case .exact: return "Amounts"
        case .percentage: return "%"
        case .shares: return "Shares"
        }
    }
}

enum ShareDraft: Equatable {
    case ready(Share)
    case missing(String)
}

/// Who shares a bill, and how: you are always in it. `values` is each one's amount, percentage or number of shares, and
/// `mine` your own; neither is asked when it is split equally.
struct BillSplit: Equatable {
    var method = SplitMethod.equal
    var people: [String] = []
    var values: [String: String] = [:]
    var mine = ""

    /// Another way to split: what was typed means something else now (₹300 is not 300%).
    mutating func use(_ next: SplitMethod) {
        guard next != method else { return }
        method = next
        values = [:]
        mine = ""
    }

    mutating func toggle(_ person: String) {
        if people.contains(person) {
            people.removeAll { $0 == person }
            values[person] = nil
        } else {
            people.append(person)
        }
    }
}

private func nothing(_ amount: String) -> Bool { amount.allSatisfy { $0 == "0" || $0 == "." } }

func billShare(_ amount: String, _ split: BillSplit) -> ShareDraft {
    if nothing(amount) { return .missing("Enter an amount") }
    if split.people.isEmpty { return .missing("Choose who shares it") }
    if split.method == .equal {
        return .ready(Share(kind: "expense", method: split.method.rawValue, people: split.people.map { SharePerson(contactId: $0) }))
    }
    if split.mine.isEmpty { return .missing("Give your own share") }
    if split.people.contains(where: { (split.values[$0] ?? "").isEmpty }) { return .missing("Give everyone a share") }
    return .ready(Share(kind: "expense", method: split.method.rawValue, selfValue: split.mine,
                        people: split.people.map { SharePerson(contactId: $0, value: split.values[$0]) }))
}

/// The accounts a shared bill was paid from, as its rows: one, or several with the last taking the rest.
func paidFrom(_ amount: String, account: String?, several: [AccountShare], names: (String) -> String) -> Draft {
    if several.count > 1 {
        guard case .ready(let rows) = severalDraft(amount, side: "credit", several, other: nil, names: names) else {
            return severalDraft(amount, side: "credit", several, other: nil, names: names)
        }
        return .ready(rows.filter { $0.side == "credit" })
    }
    guard let account else { return .missing("Choose where it was paid from") }
    return .ready([EntryRow(choice: account, side: "credit", amount: amount)])
}

/// An income: `from` is the earning category, `to` the account it was paid into, `values` each person's part of it, and
/// `received` what each of them received of it for you.
func incomeShare(_ amount: String, from: String?, to: String?, people: [String], values: [String: String],
                 received: [String: String] = [:]) -> ShareDraft {
    if nothing(amount) { return .missing("Enter an amount") }
    guard let from else { return .missing("Choose where it was earned from") }
    guard let to else { return .missing("Choose where it was paid into") }
    if people.isEmpty { return .missing("Choose who shares it") }
    if people.contains(where: { (values[$0] ?? "").isEmpty }) { return .missing("Say each person's part") }
    return .ready(Share(kind: "income", categoryId: from, accountId: to, people: people.map { id in
        SharePerson(contactId: id, theirs: values[id], received: (received[id] ?? "").isEmpty ? nil : received[id])
    }))
}

/// "Asha", "Asha and Ravi", "Asha, Ravi and Meera".
func namesOf(_ names: [String]) -> String {
    guard let last = names.last, names.count > 1 else { return names.first ?? "" }
    return names.dropLast().joined(separator: ", ") + " and " + last
}

/// "Your share is ₹1,000. Asha still owes you ₹1,000."
func stillOwed(_ shared: SharedWith, money: (String) -> String) -> String {
    let owing = shared.people.filter { $0.direction == "receivable" && sign(of: $0.outstanding) != .none }
    let yours = "Your share is \(money(shared.yourShare))."
    guard let first = owing.first else { return yours }
    let who = owing.count == 1 ? "\(first.name) still owes" : "\(owing.count) people still owe"
    return "\(yours) \(who) you \(money(shared.stillOwed))."
}

/// Where a person on a bill stands: "Owes you", "Paid you back · 24 Dec". A bill recorded before 2026-12-22 may be one
/// they paid part of: then you owe them.
func standing(_ p: SharedPerson, today: String, money: (String) -> String) -> String {
    let payable = p.direction == "payable"
    if sign(of: p.outstanding) != .none {
        let word = payable ? "You owe them" : "Owes you"
        return money(p.outstanding) == money(p.share) ? word : "\(word) \(money(p.outstanding))"
    }
    guard let day = p.settledOn else { return "Nothing owed" }
    return (payable ? "You paid them back · " : "Paid you back · ") + shortDate(day, today: today)
}
