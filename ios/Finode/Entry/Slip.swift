import Foundation

// Everything about one entry, in the cards of related rows that it is recorded in (2027-01-02, project files
// transaction-page/cards/): a group per fact with a quiet label at the left. What each row says is worked out here, as the
// web's Slip.tsx and Android's Slip.kt do; UI/Transactions/SlipCard.swift draws it.

/// What leads a row.
enum SlipMark: Equatable {
    case tile(String, tint: String?)
    /// An account's own icon, with no tile: blue inside the budget, grey outside it.
    case account(String, inBudget: Bool)
    /// Every envelope has the same mark: which one it is, its name says (envelopes have no icons of their own).
    case envelope
    /// Nothing chosen yet.
    case missing(envelope: Bool)
}

/// Which split a sheet edits.
enum SplitWhat: String, Identifiable {
    case categories, envelopes
    var id: String { rawValue }
}

/// Where a row leads.
enum SlipGoal: Equatable {
    case account(String), contact(String), entry(String)
    case split(SplitWhat)
}

struct SlipItem: Equatable {
    let mark: SlipMark
    /// For what is still to choose, what the Choose button in its place is read out as.
    let name: String
    var sub: String? = nil
    /// Without its sign; nil when it is simply the entry's whole amount.
    var amount: String? = nil
    var sign: Sign = .none
    var goal: SlipGoal? = nil

    var missing: Bool {
        if case .missing = mark { return true }
        return false
    }
}

/// The card a group stands in: under the entry's first line, with the accounts, or one of its own.
enum SlipPlace { case top, accounts, envelope, related }

struct SlipGroup: Equatable, Identifiable {
    let label: String
    let place: SlipPlace
    var items: [SlipItem]
    var id: String { label }
}

/// How close together the slip's rows stand (the owner's choice, 2026-12-26: as tall as a list's rows, and closer only
/// for an entry that would not fit the screen that way).
enum SlipFit {
    /// As in the lists: their height and their text.
    case list
    case closer, closest

    /// `items`: the groups' rows and the tags' one. `words`: the note's one, when there is a note.
    init(items: Int, words: Int) {
        self = items >= 13 ? .closest : items + words > 10 ? .closer : .list
    }
}

private let openingIcon = "flag"

private func size(_ amount: String) -> String { amount.hasPrefix("-") ? String(amount.dropFirst()) : amount }
private func isMore(_ amount: String) -> Bool { sign(of: amount) == .incoming }

/// Where a contact's share of a bill stands: "owes you", "owes you ₹500", "paid 24 Dec". A bill recorded before
/// 2026-12-22 may be one they paid part of: then you owe them.
func standing(_ p: SharedContact, today: String, money: (String) -> String) -> String {
    let payable = p.direction == "payable"
    if sign(of: p.outstanding) != .none {
        let word = payable ? "you owe them" : "owes you"
        return money(p.outstanding) == money(p.share) ? word : "\(word) \(money(p.outstanding))"
    }
    guard let day = p.settledOn else { return "nothing owed" }
    return (payable ? "you paid " : "paid ") + shortDate(day, today: today)
}

/// The slip's groups, card by card in their order; the note and the tags stand between the last two. `money` writes an
/// amount with its currency.
func slipGroups(_ d: TransactionDetails, today: String, money: (String) -> String) -> [SlipGroup] {
    let kind = d.row.kind
    // A line without an account is a category's or what waits for one: the Category group says those.
    let from = d.fromLines.filter { $0.accountId != nil }
    let to = d.toLines.filter { $0.accountId != nil }
    let contacts = d.sharedWith?.contacts ?? []
    let shared = Set(contacts.map(\.contactId))

    func account(_ line: DetailLine) -> SlipItem {
        let mark: SlipMark
        var goal: SlipGoal?
        if let contact = line.contactId {
            mark = .tile("user", tint: nil)
            goal = .contact(contact)
        } else {
            mark = line.icon.map { SlipMark.account($0, inBudget: line.inBudget == true) } ?? .tile("user", tint: nil)
            goal = line.icon == openingIcon ? nil : line.accountId.map { SlipGoal.account($0) }
        }
        return SlipItem(mark: mark, name: line.name, sub: line.postedOn.map { "on " + shortDate($0, today: today) },
                        amount: line.amount, goal: goal)
    }
    // On an expense the money's far side is what it was spent on, so a person there is one it was shared with.
    let far = kind == "expense" ? to : kind == "income" ? from : []
    let alongside = far.filter { line in line.contactId.map { !shared.contains($0) } ?? false }
    let fromItems = (kind == "income" ? from.filter { $0.contactId == nil } : from).map(account)
    let toItems = (kind == "expense" ? to.filter { $0.contactId == nil } : to).map(account)

    var category: [SlipItem] = []
    if let c = d.categories, c.kind != "none" {
        let goal: SlipGoal? = c.editable ? .split(.categories) : nil
        category = c.parts.map { SlipItem(mark: .tile($0.icon, tint: $0.tint), name: $0.name, amount: $0.amount, goal: goal) }
        if isMore(c.left) { category.append(SlipItem(mark: .missing(envelope: false), name: c.editable ? "Choose a category" : "None yet",
                                                      amount: c.left, goal: goal)) }
    }

    var envelope: [SlipItem] = []
    if let e = d.envelopes {
        envelope = e.parts.map { p in
            let left = p.balance.map { sign(of: $0) == .outgoing ? "\(money(size($0))) short" : "\(money($0)) left" }
            return SlipItem(mark: .envelope, name: p.name, sub: left, amount: p.amount, goal: .split(.envelopes))
        }
        if e.direction != "none", isMore(e.left) {
            // Money coming in belongs in Unallocated, and so does an opening balance going out: neither is unfinished.
            let settled = e.direction == "in" || (d.fromLines + d.toLines).contains { $0.icon == openingIcon }
            envelope.append(SlipItem(mark: settled ? .envelope : .missing(envelope: true), name: settled ? "Unallocated" : "Choose an envelope",
                                     amount: e.left, goal: .split(.envelopes)))
        }
        if let dues = e.dues, isMore(dues) { envelope.append(SlipItem(mark: .envelope, name: "Credit Dues", amount: dues)) }
    }

    let with = contacts.map {
        SlipItem(mark: .tile("user", tint: nil), name: $0.name, sub: standing($0, today: today, money: money), amount: $0.share, goal: .contact($0.contactId))
    } + alongside.map(account)
    let related = (d.relatedTo.map { [$0] } ?? d.related ?? []).map {
        SlipItem(mark: .tile($0.icon.isEmpty ? "circle-dashed" : $0.icon, tint: $0.tint), name: $0.title, sub: shortDate($0.date, today: today),
                 amount: $0.amount, sign: sign(ofKind: $0.kind), goal: .entry($0.id))
    }

    /// An amount only where it says something: one of several, or not the whole.
    func needed(_ items: [SlipItem]) -> [SlipItem] {
        guard items.count == 1, let only = items.first, let amount = only.amount, money(size(amount)) == money(d.row.amount) else { return items }
        return [SlipItem(mark: only.mark, name: only.name, sub: only.sub, goal: only.goal)]
    }
    // An expense's and an income's own account comes first; a transfer reads From, then Into.
    let paid = SlipGroup(label: kind == "expense" ? "Account" : "From", place: .accounts, items: needed(fromItems))
    let reached = SlipGroup(label: kind == "income" ? "Account" : "Into", place: .accounts, items: needed(toItems))
    let groups = [SlipGroup(label: "Split", place: .top, items: with)] + (kind == "income" ? [reached, paid] : [paid, reached]) + [
        SlipGroup(label: "Category", place: .accounts, items: needed(category)),
        SlipGroup(label: "Envelope", place: .envelope, items: needed(envelope)),
        SlipGroup(label: "Related", place: .related, items: related),
    ]
    return groups.filter { !$0.items.isEmpty }.map { group in
        SlipGroup(label: group.label, place: group.place, items: group.items.map { item in
            var item = item
            item.amount = item.amount.map(size)
            return item
        })
    }
}
