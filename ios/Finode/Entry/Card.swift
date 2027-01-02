import Foundation

// The Add screen's card (2026-12-24, the owner's choice): the accounts, the category and the envelope of an entry, a row
// each, or several with an amount each. Everything here is worked out from what was chosen and typed; the server checks
// that the sides add up. A category never picks an envelope: the two are unrelated.

/// A part of the card. `from` and `to` are the entry's sides; one of them is the category of an expense or an income.
enum Part: String, Identifiable, CaseIterable {
    case from, to, envelopes
    var id: String { rawValue }
}

/// A row someone chose: an account, a category or an envelope.
struct CardRow: Equatable, Identifiable {
    var id = UUID()
    var choice: String
    /// What was typed for it. The last row nobody typed an amount for takes the rest, so one row is the whole amount.
    var amount = ""
    /// The day the account posts its line, when it is not the entry's own.
    var postsOn: String? = nil

    var typed: Bool { !amount.isEmpty }

    static func == (a: CardRow, b: CardRow) -> Bool { a.choice == b.choice && a.amount == b.amount && a.postsOn == b.postsOn }
}

/// What was chosen and typed.
struct EntryCard: Equatable {
    var kind = Kind.expense
    var total = ""
    var from: [CardRow] = []
    var to: [CardRow] = []
    var envelopes: [CardRow] = []
    /// What a part's amounts were typed for, where that was one's own share of a bill; else they were for the whole entry.
    /// A bill shared (or no longer) after its rows were filled in shows them scaled from it, and keeps what was typed, so
    /// that taking the contacts off brings it back.
    var typedFor: [Part: String] = [:]
    /// How many decimals the currency has.
    var places = 2

    subscript(part: Part) -> [CardRow] {
        get {
            switch part {
            case .from: return from
            case .to: return to
            case .envelopes: return envelopes
            }
        }
        set {
            switch part {
            case .from: from = newValue
            case .to: to = newValue
            case .envelopes: envelopes = newValue
            }
        }
    }

    /// Another kind: what it does not offer is unchosen, and the envelopes with it (the money goes another way). Between an
    /// expense and an income the account goes along: it was paid from, and is now paid into. So does a transfer's, where the
    /// new kind has it on the other side and that side is empty.
    mutating func turn(_ next: Kind, _ groups: [PickGroup]) {
        guard next != kind else { return }
        if kind != .transfer, next != .transfer { (from, to) = (next == .expense ? to : [], next == .income ? from : []) }
        let other = next == .expense ? to : next == .income ? from : []
        kind = next
        for part in [Part.from, .to] {
            let options = Set(offered(side(next, part), groups).flatMap { $0.options.map(\.id) })
            self[part].removeAll { !options.contains($0.choice) }
            if part != categoryPart(next), self[part].isEmpty { self[part] = other.filter { options.contains($0.choice) } }
        }
        envelopes = []
        typedFor = [:]
    }

    /// A part about to be changed: its amounts become the ones drawn, and are from then on typed for that.
    mutating func takeDrawn(_ part: Part, _ laid: CardLayout) {
        if laid.scaled.contains(part) {
            for i in self[part].indices where self[part][i].typed {
                let id = self[part][i].id
                if let shown = laid.rows[part]?.first(where: { $0.id == id }) { self[part][i].amount = shown.value }
            }
        }
        guard let types = laid.typesFor[part] else { return typedFor[part] = nil }
        if !types.isEmpty { typedFor[part] = types }
    }

    /// A transfer turned round.
    mutating func swap() {
        (from, to) = (to, from)
        envelopes = []
    }

    /// Choose `id` on a row, or on the one still open (`row` nil).
    mutating func choose(_ id: String, _ part: Part, row: UUID?) {
        if let at = self[part].firstIndex(where: { $0.id == row }) {
            self[part][at].choice = id
        } else {
            self[part].append(CardRow(choice: id))
        }
    }

    /// The ones ticked become the rows: those already there keep their amounts. Where one went and every other has its
    /// amount, the last takes what it left.
    mutating func tick(_ ids: [String], _ part: Part) {
        let before = self[part]
        let kept = before.filter { ids.contains($0.choice) }
        var rows = kept + ids.filter { id in !kept.contains { $0.choice == id } }.map { CardRow(choice: $0) }
        if kept.count < before.count || rows.count == 1, rows.allSatisfy(\.typed), !rows.isEmpty { rows[rows.count - 1].amount = "" }
        self[part] = rows
    }

    /// The entry's date moved: a line cannot post before it, and one on the same day says nothing.
    mutating func dated(_ day: String) {
        for part in [Part.from, .to] {
            for i in self[part].indices where (self[part][i].postsOn ?? "9") <= day { self[part][i].postsOn = nil }
        }
    }
}

/// A shared bill's split as the server works it out; empty until it has.
struct BillShare: Equatable {
    var mine = ""
    var owed = ""
}

/// Whether the entry takes money out of the budget or brings it in.
enum Way { case out, into }

/// A row as it is drawn: a chosen one, or the open one still to be chosen (`choice` nil).
struct LaidRow: Equatable, Identifiable {
    let id: UUID
    let choice: String?
    /// What it comes to, or "" while that is not known.
    let value: String
    /// Whether it takes what the others leave.
    let rest: Bool
    let postsOn: String?
}

struct CardLayout {
    let rows: [Part: [LaidRow]]
    /// What each part adds up to ("" while it is not known).
    let whole: [Part: String]
    let way: Way?
    /// With a person on it, an entry says whether it is kept inside the budget, and its envelopes only where it is not.
    let contact: Bool
    /// Money with a contact kept outside the budget: what leaves (or comes into) Cash and Credit has envelopes.
    var outside = false
    /// Whether nothing of a shared bill is yours (the others owe all of it): there is nothing to sort.
    var theirs = false
    /// The parts whose amounts are what was typed, scaled to another total.
    var scaled: Set<Part> = []
    /// What an amount typed now is for, where that is one's own share of a bill ("" while it is not known).
    var typesFor: [Part: String] = [:]

    func over(_ part: Part) -> String? {
        let more = (rows[part] ?? []).map { figure($0.value) }.total() - figure(whole[part])
        return more > 0 && figure(whole[part]) > 0 ? text(more) : nil
    }

    /// How many rows the card shows.
    var count: Int { rows.filter { $0.key != .envelopes || way != nil }.values.map(\.count).reduce(0, +) }
}

private let openRow = UUID()

private func figure(_ text: String?) -> Decimal { Decimal(string: text ?? "", locale: Locale(identifier: "en_US_POSIX")) ?? 0 }

private func text(_ value: Decimal) -> String { NSDecimalNumber(decimal: value).description(withLocale: Locale(identifier: "en_US_POSIX")) }

/// An amount as the keypad would have typed it: "120.00000000" is "120".
func typedAmount(_ value: String?, places: Int) -> String {
    let parts = cleanAmount(value ?? "", places: places).split(separator: ".", omittingEmptySubsequences: false)
    return parts.dropFirst().allSatisfy { $0.allSatisfy { $0 == "0" } } ? String(parts[0]) : parts.joined(separator: ".")
}

/// The rows an entry starts with. What no picker offers is not chosen (a line on plain Expenses waits for its category).
/// Several rows keep their amounts, the last following the total when together they are all of `whole`.
func startRows(_ rows: [FormRow], whole: String? = nil, places: Int, offers: (String) -> Bool) -> [CardRow] {
    let chosen = rows.filter { $0.choice.map(offers) == true }
    let all = whole.map { figure($0) == chosen.map { figure($0.amount) }.total() } ?? (chosen.count == rows.count)
    return chosen.enumerated().map { index, row in
        CardRow(choice: row.choice!, amount: all && index == chosen.count - 1 ? "" : typedAmount(row.amount, places: places), postsOn: row.postedOn)
    }
}

private func laid(_ rows: [CardRow], _ whole: String) -> [LaidRow] {
    let rest = figure(whole) - rows.map { figure($0.amount) }.total()
    let left = rest > 0 ? text(rest) : ""
    let last = rows.lastIndex { !$0.typed }
    var out = rows.enumerated().map { index, row in
        LaidRow(id: row.id, choice: row.choice, value: row.typed ? row.amount : index == last ? left : "", rest: index == last, postsOn: row.postsOn)
    }
    if last == nil, rows.isEmpty || rest > 0 { out.append(LaidRow(id: openRow, choice: nil, value: left, rest: true, postsOn: nil)) }
    return out
}

/// `rows` typed for `from`, in the same proportions for `to`. Amounts that were all of it are all of it again: the last
/// takes what rounding leaves.
private func scaled(_ rows: [CardRow], _ from: Decimal, _ to: Decimal, places: Int) -> [CardRow] {
    func rounded(_ value: Decimal) -> Decimal {
        var before = value, after = Decimal()
        NSDecimalRound(&after, &before, places, .plain)
        return after
    }
    var parts = rows.map { $0.typed ? rounded(figure($0.amount) * to / from) : nil }
    if let last = parts.lastIndex(where: { $0 != nil }), rows.map({ figure($0.amount) }).total() == from {
        parts[last] = nil
        parts[last] = rounded(to - parts.compactMap { $0 }.total())
    }
    return zip(rows, parts).map { row, part in
        guard let part else { return row }
        var now = row
        // "333.30", as it would have been typed.
        let digits = text(part).split(separator: ".")
        now.amount = String(digits[0]) + (digits.count > 1 ? "." + String(digits[1]).padding(toLength: places, withPad: "0", startingAt: 0) : "")
        return now
    }
}

/// The card worked out: the rows with their amounts, and how much of the entry its envelopes can cover, which is only
/// what left Cash and Credit (or came back to them), and only the person's own share of a shared bill (`bill`).
/// `outside`: money with a contact is kept outside the budget.
func layOut(_ card: EntryCard, _ groups: [PickGroup], bill: BillShare? = nil, outside: Bool = false) -> CardLayout {
    let category = categoryPart(card.kind)
    func whole(_ part: Part) -> String { part == category ? bill?.mine ?? card.total : card.total }
    var moved: Set<Part> = []
    // `entire`: what the part adds up to when nobody shares the entry.
    func rows(_ part: Part, _ whole: String, _ entire: String) -> [LaidRow] {
        let base = figure(card.typedFor[part] ?? entire), now = figure(whole)
        guard base != now, base > 0, now > 0, card[part].contains(where: \.typed) else { return laid(card[part], whole) }
        moved.insert(part)
        return laid(scaled(card[part], base, now, places: card.places), whole)
    }
    func side(_ part: Part) -> [LaidRow] { part == category ? rows(part, whole(part), card.total) : laid(card[part], card.total) }
    let from = side(.from), to = side(.to)
    let contact = (card.from + card.to).contains { groupOf($0.choice, groups) == "Contacts" }
    func budget(_ rows: [LaidRow]) -> [LaidRow] { rows.filter { budgetGroups.contains(groupOf($0.choice, groups) ?? "") } }
    let gave = budget(from), given = budget(to)

    var way: Way?
    var covers = ""
    var entire = ""
    let account = card.kind == .expense ? card.from : card.to
    let apart = contact && outside && card.kind == .transfer
    let unpaired = card.kind == .transfer && (card.from.isEmpty || card.to.isEmpty)
    if apart, unpaired {
        // No account of one's own yet: most money lent or borrowed is from the budget or into it.
        way = card.to.isEmpty ? .into : .out
        covers = card.total
        entire = card.total
    } else if contact && !apart || unpaired {
        way = nil
    } else if card.kind != .transfer && account.isEmpty {
        // No account yet: most entries are paid from the budget, so the row is there from the start.
        way = card.kind == .expense ? .out : .into
        covers = bill?.mine ?? card.total
        entire = card.total
    } else if figure(card.total) > 0 && bill?.mine != "" {
        let all = gave.map { figure($0.value) }.total() - given.map { figure($0.value) }.total()
        let crossed = all - figure(bill?.owed)
        entire = text(abs(all))
        way = crossed > 0 ? .out : crossed < 0 ? .into : nil
        covers = crossed == 0 ? "" : text(abs(crossed))
    } else if gave.isEmpty != given.isEmpty {
        way = gave.isEmpty ? .into : .out
    }
    let paid = rows(.envelopes, covers, entire)
    var typesFor: [Part: String] = [:]
    if let bill, let category { typesFor = [category: bill.mine, .envelopes: covers] }
    return CardLayout(rows: [.from: from, .to: to, .envelopes: paid],
                      whole: [.from: whole(.from), .to: whole(.to), .envelopes: covers], way: way, contact: contact, outside: apart,
                      theirs: bill.map { !$0.mine.isEmpty && figure($0.mine) == 0 } ?? false,
                      scaled: moved, typesFor: typesFor)
}

/// The parts the card shows, in order: the account first, then what it was for, then the envelopes.
func partsShown(_ kind: Kind, _ card: CardLayout) -> [Part] {
    let category = categoryPart(kind)
    let sides: [Part] = category == .from ? [.to, .from] : [.from, .to]
    return sides.filter { !(card.theirs && $0 == category) } + (card.way == nil ? [] : [.envelopes])
}

/// An entry ready to be sent, or what is missing.
enum Draft: Equatable {
    /// `envelopes` nil: nothing is said of them (money with a contact inside the budget).
    case ready([EntryRow], envelopes: [EnvelopePartBody]?)
    case missing(String)
}

func draft(_ card: EntryCard, _ laid: CardLayout, _ groups: [PickGroup], envelopes: [PickOption]) -> Draft {
    guard figure(card.total) > 0 else { return .missing("Enter an amount") }
    var rows: [EntryRow] = []
    let category = categoryPart(card.kind)
    for part in [Part.from, .to] {
        if part == category, laid.theirs { continue }
        for row in laid.rows[part] ?? [] {
            if row.choice == nil, part != category {
                switch card.kind {
                case .expense: return .missing("Choose where it was paid from")
                case .income: return .missing("Choose where it was paid into")
                case .transfer: return .missing("Choose both accounts")
                }
            }
            if row.value.isEmpty { return .missing("Enter an amount for \(optionOf(row.choice, groups)?.label ?? "each row"), or take it off") }
            // A category left out is saved as Uncategorised and waits in To sort.
            rows.append(EntryRow(choice: row.choice, side: part == .from ? "credit" : "debit", amount: row.value,
                                 postedOn: part == category ? nil : row.postsOn))
        }
        if let over = laid.over(part) { return .missing("The rows add up to \(over) more than the amount") }
    }
    let ids = rows.compactMap(\.choice)
    if Set(ids).count != ids.count { return .missing("Choose two different accounts") }
    if laid.contact, !laid.outside { return .ready(rows, envelopes: nil) }
    var parts: [EnvelopePartBody] = []
    for row in laid.way == nil ? [] : laid.rows[.envelopes] ?? [] {
        guard let choice = row.choice else { continue }
        if row.value.isEmpty {
            return .missing("Enter an amount for \(envelopes.first { $0.id == choice }?.label ?? "each envelope"), or take it off")
        }
        parts.append(EnvelopePartBody(envelopeId: choice, amount: row.value))
    }
    if let over = laid.over(.envelopes) { return .missing("The envelopes take \(over) more than what leaves the budget") }
    return .ready(rows, envelopes: parts)
}

/// What an envelope holds once this entry took `amount` from it (or gave it back): how much, and whether it is short.
func envelopeAfter(_ balance: String?, _ amount: String, back: Bool = false) -> (amount: String, short: Bool) {
    let after = figure(balance) + (back ? figure(amount) : -figure(amount))
    return (text(abs(after)), after < 0)
}
