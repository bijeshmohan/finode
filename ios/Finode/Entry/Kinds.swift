import Foundation

// What each kind of entry offers on each side, and which lines carry a category. The server holds the same rules
// (TransactionService._check_crossing, services/entry.check_blank) and refuses anything else; this only keeps the
// screen from offering what it would refuse.

enum Kind: String, CaseIterable, Identifiable {
    case expense, income, transfer
    var id: String { rawValue }
    var label: String { rawValue.capitalized }
}

/// The pickers' headings (services/pickers.py): the budget's account types, the ones outside it, and the categories.
let budgetGroups = ["Cash", "Credit"]
let outsideGroups = ["Reserve", "Loan"]
private let accountGroups = budgetGroups + outsideGroups
// A transfer can also go to or come from a person: lending to them, borrowing from them.
private let transferGroups = accountGroups + ["People"]
let spendingGroup = "Expenses"
let earningGroup = "Income"

struct SideSpec: Equatable {
    let title: String
    let groups: [String]
}

func fromSide(_ kind: Kind) -> SideSpec {
    switch kind {
    case .expense: return SideSpec(title: "Paid from", groups: accountGroups)
    case .income: return SideSpec(title: "Earned from", groups: [earningGroup])
    case .transfer: return SideSpec(title: "From", groups: transferGroups)
    }
}

func toSide(_ kind: Kind) -> SideSpec {
    switch kind {
    case .expense: return SideSpec(title: "Spent on", groups: [spendingGroup])
    case .income: return SideSpec(title: "Paid into", groups: accountGroups)
    case .transfer: return SideSpec(title: "To", groups: transferGroups)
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

/// An expense paid from a Reserve or a Loan, or income paid into one, stays outside the budget (interest added to a
/// loan, interest earned on a fund): it takes no category at all.
func noCategory(_ kind: Kind, account: String?, _ groups: [PickGroup]) -> Bool {
    kind != .transfer && outsideGroups.contains(groupOf(account, groups) ?? "")
}

/// A transfer between the budget and a Reserve or a Loan crosses the budget's edge, so the outside line says what it
/// was for: a spending category going out (SIP, EMI), an earning one coming back (Redeemed, Borrowed). Nil when no
/// category is asked for; else the group it is picked from. `outsidePeople`: money lent to or borrowed from a person
/// outside the budget (their Outside account), so a person counts as outside too (Lent, Borrowed).
func crossingCategoryGroup(_ kind: Kind, from: String?, to: String?, _ groups: [PickGroup], outsidePeople: Bool = false) -> String? {
    guard kind == .transfer else { return nil }
    let outside = outsidePeople ? outsideGroups + ["People"] : outsideGroups
    let a = groupOf(from, groups) ?? "", b = groupOf(to, groups) ?? ""
    if budgetGroups.contains(a) && outside.contains(b) { return spendingGroup }
    if outside.contains(a) && budgetGroups.contains(b) { return earningGroup }
    return nil
}

/// Whether a transfer is with a person, so it can be kept inside the budget or outside it.
func withPerson(_ kind: Kind, from: String?, to: String?, _ groups: [PickGroup]) -> Bool {
    kind == .transfer && (groupOf(from, groups) == "People" || groupOf(to, groups) == "People")
}

/// What the person chose, as /api/entries rows (a credit and a debit of the same amount), or why it can't be saved.
enum Draft: Equatable {
    case ready([EntryRow])
    case missing(String)
}

/// `askCrossing`: whether a transfer over the budget's edge must say what it was for. The Add page asks no category
/// (2026-12-15): the outside line then waits on Envelopes; a person's loan kept outside the budget still names one.
func draft(_ kind: Kind, amount: String, from: String?, to: String?, category: String?, _ groups: [PickGroup],
           outsidePeople: Bool = false, askCrossing: Bool = true) -> Draft {
    if amount.isEmpty || amount.allSatisfy({ $0 == "0" || $0 == "." }) { return .missing("Enter an amount") }
    switch kind {
    case .expense:
        guard let from else { return .missing("Choose where it was paid from") }
        // The category is optional (2026-12-13): left out, the entry waits as Uncategorised and is filed from Envelopes.
        let bare = noCategory(kind, account: from, groups)
        return .ready([EntryRow(choice: from, side: "credit", amount: amount),
                       EntryRow(choice: bare ? nil : to, side: "debit", amount: amount)])
    case .income:
        guard let to else { return .missing("Choose where it was paid into") }
        let bare = noCategory(kind, account: to, groups)
        return .ready([EntryRow(choice: bare ? nil : from, side: "credit", amount: amount),
                       EntryRow(choice: to, side: "debit", amount: amount)])
    case .transfer:
        guard let from, let to else { return .missing("Choose both accounts") }
        if from == to { return .missing("Choose two different accounts") }
        let crossing = crossingCategoryGroup(kind, from: from, to: to, groups, outsidePeople: outsidePeople)
        if crossing != nil && category == nil && (askCrossing || outsidePeople) { return .missing("Say what it was for") }
        return .ready([
            EntryRow(choice: from, side: "credit", amount: amount, categoryId: crossing == earningGroup ? category : nil),
            EntryRow(choice: to, side: "debit", amount: amount, categoryId: crossing == spendingGroup ? category : nil),
        ])
    }
}

/// The rows with `account`'s line posted on `day` instead of the entry's own `date` (a card that posts later).
func withPostingDay(_ rows: [EntryRow], account: String?, day: String?, date: String) -> [EntryRow] {
    guard let account, let day, day != date else { return rows }
    return rows.map { row in
        guard row.choice == account else { return row }
        var moved = row
        moved.postedOn = day
        return moved
    }
}
