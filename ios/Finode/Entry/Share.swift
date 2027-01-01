import Foundation

// A bill or an income shared with contacts, as the Add screen builds it. The server works out every share and what is
// owed; this only says what is still missing before it is asked. A bill is always one you paid (2026-12-22): who else
// paid is not asked, and its accounts, category and envelope are the page's own (Entry/Card.swift).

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
    var contacts: [String] = []
    var values: [String: String] = [:]
    var mine = ""

    /// Another way to split: what was typed means something else now (₹300 is not 300%).
    mutating func use(_ next: SplitMethod) {
        guard next != method else { return }
        method = next
        values = [:]
        mine = ""
    }

    mutating func toggle(_ contact: String) {
        if contacts.contains(contact) {
            contacts.removeAll { $0 == contact }
            values[contact] = nil
        } else {
            contacts.append(contact)
        }
    }
}

private func nothing(_ amount: String) -> Bool { amount.allSatisfy { $0 == "0" || $0 == "." } }

func billShare(_ amount: String, _ split: BillSplit) -> ShareDraft {
    if nothing(amount) { return .missing("Enter an amount") }
    if split.contacts.isEmpty { return .missing("Choose who shares it") }
    if split.method == .equal {
        return .ready(Share(kind: "expense", method: split.method.rawValue, contacts: split.contacts.map { ShareContact(contactId: $0) }))
    }
    if split.mine.isEmpty { return .missing("Give your own share") }
    if split.contacts.contains(where: { (split.values[$0] ?? "").isEmpty }) { return .missing("Give everyone a share") }
    return .ready(Share(kind: "expense", method: split.method.rawValue, selfValue: split.mine,
                        contacts: split.contacts.map { ShareContact(contactId: $0, value: split.values[$0]) }))
}

/// An income: `from` is the earning category, `to` the account it was paid into, `values` each contact's part of it, and
/// `received` what each of them received of it for you. One who only received some of it has no part.
func incomeShare(_ amount: String, from: String?, to: String?, contacts: [String], values: [String: String],
                 received: [String: String] = [:]) -> ShareDraft {
    if nothing(amount) { return .missing("Enter an amount") }
    guard let from else { return .missing("Choose a category for shared income") }
    guard let to else { return .missing("Choose where it was paid into") }
    if contacts.isEmpty { return .missing("Choose who shares it") }
    func typed(_ amounts: [String: String], _ id: String) -> String? { amounts[id].flatMap { $0.isEmpty ? nil : $0 } }
    if contacts.contains(where: { typed(values, $0) == nil && typed(received, $0) == nil }) { return .missing("Say each contact's part") }
    return .ready(Share(kind: "income", categoryId: from, accountId: to, contacts: contacts.map { id in
        ShareContact(contactId: id, theirs: typed(values, id), received: typed(received, id))
    }))
}

/// "Asha", "Asha and Ravi", "Asha, Ravi and Meera".
func namesOf(_ names: [String]) -> String {
    guard let last = names.last, names.count > 1 else { return names.first ?? "" }
    return names.dropLast().joined(separator: ", ") + " and " + last
}
