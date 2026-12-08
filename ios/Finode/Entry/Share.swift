import Foundation

// A bill or an income shared with people, as the Add screen's Share builds it. The server works out every share and
// what is owed; this only says what is still missing before it is asked.

/// How a bill is shared: equally, or by each one's amount, percentage or number of shares.
enum SplitMethod: String, CaseIterable, Identifiable {
    case equal, exact, percentage, shares
    var id: String { rawValue }
    var label: String {
        switch self {
        case .equal: return "Equal"
        case .exact: return "Amounts"
        case .percentage: return "%"
        case .shares: return "Shares"
        }
    }
    var hint: String {
        switch self {
        case .equal: return ""
        case .exact: return "Each one's amount"
        case .percentage: return "Each one's percentage"
        case .shares: return "Each one's number of shares"
        }
    }
}

enum ShareDraft: Equatable {
    case ready(Share)
    case missing(String)
}

/// A bill: `from` is the account you paid from, `to` the spending category. An income: `from` is the earning category,
/// `to` the account it was paid into, and `values` each person's part of it. `mine` is your own share of a bill not
/// shared equally. `paid` is what each person paid of a bill or received of an income for you, and `selfPaid` what you
/// paid of a bill (blank: whatever the others did not).
func shareDraft(_ kind: Kind, amount: String, from: String?, to: String?, people: [String], method: SplitMethod,
                values: [String: String], mine: String, paid: [String: String] = [:], selfPaid: String = "") -> ShareDraft {
    func paidBy(_ id: String) -> String? { (paid[id] ?? "").isEmpty ? nil : paid[id] }
    let you: String? = selfPaid.isEmpty ? nil : selfPaid
    if amount.isEmpty || amount.allSatisfy({ $0 == "0" || $0 == "." }) { return .missing("Enter an amount") }
    switch kind {
    case .expense:
        guard let from else { return .missing("Choose where it was paid from") }
        guard let to else { return .missing("Choose what it was spent on") }
        if people.isEmpty { return .missing("Choose who shares it") }
        if method == .equal {
            return .ready(Share(kind: "expense", categoryId: to, accountId: from, method: method.rawValue, selfPaid: you,
                                people: people.map { SharePerson(contactId: $0, paid: paidBy($0)) }))
        }
        if mine.isEmpty { return .missing("Give your own share") }
        if people.contains(where: { (values[$0] ?? "").isEmpty }) { return .missing("Give everyone a share") }
        return .ready(Share(kind: "expense", categoryId: to, accountId: from, method: method.rawValue, selfValue: mine,
                            selfPaid: you, people: people.map { SharePerson(contactId: $0, value: values[$0], paid: paidBy($0)) }))
    case .income:
        guard let from else { return .missing("Choose where it was earned from") }
        guard let to else { return .missing("Choose where it was paid into") }
        if people.isEmpty { return .missing("Choose who shares it") }
        if people.contains(where: { (values[$0] ?? "").isEmpty }) { return .missing("Say each person's part") }
        return .ready(Share(kind: "income", categoryId: from, accountId: to,
                            people: people.map { SharePerson(contactId: $0, theirs: values[$0], received: paidBy($0)) }))
    case .transfer:
        return .missing("A transfer is not shared")
    }
}
