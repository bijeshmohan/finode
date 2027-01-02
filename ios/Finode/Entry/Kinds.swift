import Foundation

// What each kind of entry offers on each side, and what the sides are called.

enum Kind: String, CaseIterable, Identifiable {
    case expense, income, transfer
    var id: String { rawValue }
    var label: String { rawValue.capitalized }
}

/// The pickers' headings (services/pages/pickers.py): the budget's account types, the ones outside it, and the categories.
let budgetGroups = ["Cash", "Credit"]
let outsideGroups = ["Reserve", "Loan"]
private let accountGroups = budgetGroups + outsideGroups
// A transfer can also go to or come from a contact: lending to them, borrowing from them.
private let transferGroups = accountGroups + ["Contacts"]
let spendingGroup = "Expenses"
let earningGroup = "Income"

struct SideSpec: Equatable {
    let title: String
    let groups: [String]
}

/// An expense or an income may touch only a Reserve or a Loan (interest): it takes a category like any other.
func side(_ kind: Kind, _ part: Part) -> SideSpec {
    switch (kind, part) {
    case (_, .envelopes): return SideSpec(title: "Envelope", groups: [])
    case (.expense, .from): return SideSpec(title: "From", groups: accountGroups)
    case (.expense, .to): return SideSpec(title: "Category", groups: [spendingGroup])
    case (.income, .from): return SideSpec(title: "Category", groups: [earningGroup])
    case (.income, .to): return SideSpec(title: "Into", groups: accountGroups)
    case (.transfer, .from): return SideSpec(title: "From", groups: transferGroups)
    case (.transfer, .to): return SideSpec(title: "To", groups: transferGroups)
    }
}

/// The side that says what an expense or an income was for; a transfer has none.
func categoryPart(_ kind: Kind) -> Part? {
    switch kind {
    case .expense: return .to
    case .income: return .from
    case .transfer: return nil
    }
}

func offered(_ spec: SideSpec, _ groups: [PickGroup]) -> [PickGroup] { groups.filter { spec.groups.contains($0.title) } }

func groupOf(_ id: String?, _ groups: [PickGroup]) -> String? {
    guard let id else { return nil }
    return groups.first { g in g.options.contains { $0.id == id } }?.title
}

func optionOf(_ id: String?, _ groups: [PickGroup]) -> PickOption? {
    guard let id else { return nil }
    return groups.lazy.compactMap { g in g.options.first { $0.id == id } }.first
}

private let usualShown = 3

/// The accounts a side offers in one tap: the ones usually chosen there, without what the entry already has (`used`).
func usualOn(_ kind: Kind, _ part: Part, _ usual: UsualAccounts?, used: [String], _ groups: [PickGroup]) -> [PickOption] {
    let ids = switch kind {
    case .expense: usual?.expense
    case .income: usual?.income
    case .transfer: part == .from ? usual?.transferFrom : usual?.transferTo
    }
    return Array((ids ?? []).filter { !used.contains($0) }.compactMap { optionOf($0, groups) }.prefix(usualShown))
}
