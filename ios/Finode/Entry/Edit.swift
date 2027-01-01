import Foundation

// Where the Add screen starts: from what the server (or the phone's own books) says an entry is. An expense, an income
// or a transfer is changed here whatever it is split into, shared with contacts or not; an entry a contact's page looks after
// and a general entry are changed where they can be shown whole.

enum EditStart: Equatable {
    case ready(EntryCard)
    /// Why this entry is not edited here: `contact` (their page looks after it) or `other`.
    case elsewhere(String)
}

func editStart(_ form: EntryFormView, places: Int = 2) -> EditStart {
    if form.contactPage != nil { return .elsewhere("contact") }
    guard Kind(rawValue: form.kind ?? "") != nil else { return .elsewhere("other") }
    return .ready(started(form, places: places))
}

private func number(_ text: String?) -> Decimal? { text.flatMap { Decimal(string: $0, locale: Locale(identifier: "en_US_POSIX")) } }

/// An edited bill's own share, as its entry has it (its categories add up to it); the preview says it again.
private func bill(of form: EntryFormView) -> BillShare? {
    guard form.mode == "split", form.kind == Kind.expense.rawValue, let total = number(form.total) else { return nil }
    let mine = (form.toRows ?? []).reduce(Decimal()) { $0 + (number($1.amount) ?? 0) }
    return BillShare(mine: "\(mine)", owed: "\(total - mine)")
}

/// What was typed for a share: an amount, a percentage or a number of shares, which may have more decimals than money.
private func typedShare(_ value: String?) -> String { number(value).map { "\($0)" } ?? "" }

/// Who shares a bill as the form has it.
func startBill(_ form: EntryFormView) -> BillSplit {
    guard form.mode == "split", form.kind == Kind.expense.rawValue, let share = form.expenseShare else { return BillSplit() }
    let values = share.contacts.filter { $0.value != nil }.map { ($0.contactId, typedShare($0.value)) }
    return BillSplit(method: SplitMethod(rawValue: share.method ?? "") ?? .equal, contacts: share.contacts.map(\.contactId),
                     values: Dictionary(values) { $1 }, mine: typedShare(share.selfValue))
}

/// Whose parts of an income the form has, and what each received of it for you.
struct IncomeStart: Equatable {
    var contacts: [String] = []
    var parts: [String: String] = [:]
    var received: [String: String] = [:]
}

func startIncome(_ form: EntryFormView) -> IncomeStart {
    guard form.mode == "split", form.kind == Kind.income.rawValue, let contacts = form.incomeShare?.contacts else { return IncomeStart() }
    var start = IncomeStart(contacts: contacts.map(\.contactId))
    for one in contacts {
        start.parts[one.contactId] = typedShare(one.theirs)
        if let got = one.received { start.received[one.contactId] = typedShare(got) }
    }
    return start
}

/// The form's rows and envelopes as the card shows them. An unknown kind (every account offered, on the web) is an expense.
/// `places`: how many decimals the currency has.
func started(_ form: EntryFormView, places: Int = 2) -> EntryCard {
    let known = Set(form.groups.flatMap { $0.options.map(\.id) })
    var card = EntryCard(kind: Kind(rawValue: form.kind ?? "") ?? .expense)
    card.places = places
    card.total = typedAmount(form.total ?? form.fromRows?.first?.amount ?? form.toRows?.first?.amount, places: places)
    // An income shared with contacts says where it came from and went apart from its rows.
    let income = form.mode == "split" && form.kind == Kind.income.rawValue ? form.incomeShare : nil
    card.from = startRows(income.map { [FormRow(choice: $0.categoryId)] } ?? form.fromRows ?? [], places: places, offers: known.contains)
    card.to = startRows(income.map { [FormRow(choice: $0.accountId)] } ?? form.toRows ?? [], places: places, offers: known.contains)
    for part in [Part.from, .to] {
        for i in card[part].indices where card[part][i].postsOn == form.date { card[part][i].postsOn = nil }
    }
    // The envelopes may cover only some of what they could: they start against all of it.
    let bill = bill(of: form)
    let covers = layOut(card, form.groups, bill: bill, outside: form.outside ?? false).whole[.envelopes]
    let envelopes = Set((form.envelopes ?? []).map(\.id))
    card.envelopes = startRows((form.envelopeRows ?? []).map { FormRow(choice: $0.envelopeId, amount: $0.amount) }, whole: covers,
                               places: places, offers: envelopes.contains)
    // A shared bill's rows are of your own share already.
    if let bill { card.typedFor = [.to: bill.mine, .envelopes: covers ?? ""] }
    return card
}
