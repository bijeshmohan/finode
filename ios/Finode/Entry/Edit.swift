import Foundation

// Editing an entry starts the Add screen from what the server says the entry is. The app edits the shapes it can
// show: one line each way, or an expense split across categories. Anything else (a bill shared with people, an entry
// a person's page looks after, a general entry) is edited where it can be shown whole.

enum EditStart: Equatable {
    /// `postedOn`: the day the account posts it, when not the entry's own (a card that posts a day or two later).
    case ready(kind: Kind, amount: String, from: String?, to: String?, category: String?, lines: [SplitLine]?,
               postedOn: String? = nil)
    /// Why this entry is not edited here: `person` (their page looks after it), `shared` or `other`.
    case elsewhere(String)
}

private func amountOf(_ value: String?) -> String { cleanAmount(value ?? "", places: 2) }

func editStart(_ form: EntryFormView) -> EditStart {
    if form.personPage != nil { return .elsewhere("person") }
    if form.mode == "split" { return .elsewhere("shared") }
    guard let kind = Kind(rawValue: form.kind ?? "") else { return .elsewhere("other") }
    let from = form.fromRows ?? []
    let to = form.toRows ?? []
    if from.count == 1 && to.count == 1 {
        return .ready(kind: kind, amount: amountOf(form.total ?? from[0].amount ?? to[0].amount), from: from[0].choice,
                      to: to[0].choice, category: from[0].categoryId ?? to[0].categoryId, lines: nil,
                      postedOn: kind == .income ? to[0].postedOn : from[0].postedOn)
    }
    if kind == .expense && from.count == 1 && to.count >= 2 {
        return .ready(kind: kind, amount: amountOf(form.total ?? from[0].amount), from: from[0].choice, to: nil, category: nil,
                      lines: to.map { SplitLine(category: $0.choice, amount: amountOf($0.amount)) }, postedOn: from[0].postedOn)
    }
    return .elsewhere("other")
}

/// A new entry started from somewhere (Pay bill, an account's or a category's page): what it already says, or nil when
/// it says nothing this screen shows (a blank form).
func newStart(_ form: EntryFormView) -> EditStart? {
    guard let kind = Kind(rawValue: form.kind ?? "") else { return nil }
    let from = form.fromRows?.first
    let to = form.toRows?.first
    if from == nil && to == nil && form.total == nil { return nil }
    return .ready(kind: kind, amount: amountOf(form.total ?? from?.amount ?? to?.amount), from: from?.choice, to: to?.choice,
                  category: from?.categoryId ?? to?.categoryId, lines: nil)
}
