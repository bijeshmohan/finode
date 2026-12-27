import Foundation

/// The forms about contacts: what was owed before finode, letting a debt go, and what sharing a bill or an income would do
/// (routers/views.py).
struct ContactsForms {
    let ledger: Ledger
    let today: CalendarDay
    let contacts: ContactsPages
    let forms: FormPages

    /// Whether anything was ever done with someone: they can then only be archived.
    func dealtWith(_ contactId: String) -> Bool {
        ledger.dealingsWith[contactId] != nil || ledger.rows.shares.contains { $0.contactId == contactId }
            || ledger.rows.lines.contains { ledger.accounts[$0.accountId]?.contactId == contactId }
    }

    /// A new opening balance, or one to change; nil when it is not this person's.
    func opening(_ contactId: String, _ entryId: String?) -> OpeningFormView? {
        guard let name = ledger.contacts[contactId]?.name else { return nil }
        guard let entryId else {
            return OpeningFormView(contactName: name, editing: false, direction: Dealings.receivable, date: today.iso, description: "", outside: false)
        }
        guard (ledger.dealingsOf[entryId] ?? []).contains(where: { $0.contactId == contactId && $0.purpose == "opening" }),
              let entry = ledger.entriesById[entryId], let owed = ledger.obligations.first(where: { $0.sourceTransactionId == entryId }) else { return nil }
        let paid = (ledger.settlementsOf[owed.id] ?? []).map { amountValue($0.amount) }.total()
        return OpeningFormView(contactName: name, editing: true, direction: owed.direction, amount: owed.originalAmount, date: entry.date,
                               description: entry.comment ?? "", paid: paid > 0 ? amountText(paid) : nil, outside: owed.outside)
    }

    /// Who owes whom on this side of the budget's edge, and the categories letting it go can count in.
    func forgive(_ contactId: String, outside: Bool) -> ForgiveFormView? {
        guard let kept = ledger.contacts[contactId] else { return nil }
        let contact = contacts.contact(kept)
        let receivable = outside ? contact.receivableOutside : contact.receivable, payable = outside ? contact.payableOutside : contact.payable
        let direction = receivable > 0 ? Dealings.receivable : payable > 0 ? Dealings.payable : nil
        let owed = direction == Dealings.payable
        let categories = PickGroup(title: owed ? "Income" : "Expenses", options: forms.categories(owed ? "income" : "expense"))
        return ForgiveFormView(contactName: contact.name, direction: direction, owed: amountText(owed ? payable : max(receivable, 0)), date: today.iso,
                               categories: outside || categories.options.isEmpty ? [] : [categories], outside: outside)
    }

    /// What sharing a bill or an income would do, with nothing saved. Throws `Refused` while it can't be saved.
    func share(_ ask: SharePreviewAsk) throws -> SharePreview {
        guard let total = Changing.value(ask.total), total > 0 else { throw Refused("amount is required!") }
        let dealings = Dealings(rows: ledger.rows, now: Date(timeIntervalSince1970: 0), today: today.iso)
        func name(_ contactId: String?) -> String { contactId.map { ledger.contacts[$0]?.name ?? "" } ?? "You" }
        if ask.share.kind == "income" {
            func parts(_ all: [Dealings.Held]) -> [IncomePart] { all.map { IncomePart(name: name($0.id), amount: amountText($0.amount)) } }
            let whose = try dealings.incomeParts(ask.share, total)
            let income = IncomePreview(yourIncome: amountText(whose.mine), theirs: parts(whose.theirs), receivedBy: parts(whose.received))
            return SharePreview(kind: "income", expense: nil, income: income)
        }
        let split = try dealings.split(ask.share, total)
        let shares = split.map { ShareLine(isSelf: $0.contactId == nil, contactId: $0.contactId, name: name($0.contactId), shareAmount: amountText($0.amount)) }
        let bill = ExpensePreview(userShare: amountText(split[0].amount), shares: shares, othersOwe: amountText(split.dropFirst().map(\.amount).total()))
        return SharePreview(kind: "expense", expense: bill, income: nil)
    }
}
