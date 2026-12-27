import Foundation

/// The forms of an account, a category and an envelope (services/pages/accounts_view.py and categories_view.py), what
/// merging two envelopes would do, and the tags the Add page offers.
struct BookForms {
    let ledger: Ledger
    let today: String
    private static let mostTags = 12

    /// The form of an account, or (for none) of a new one. Nil when it is not in the books.
    func account(_ accountId: String?) -> AccountFormView? {
        let types = ledger.typeOrder.map { AccountTypeChoice(key: $0, name: AccountTypes.names[$0]!, icon: AccountTypes.icons[$0]!) }
        guard let accountId else { return AccountFormView(types: types) }
        guard let account = ledger.accounts[accountId] else { return nil }
        return AccountFormView(types: [], editing: true, name: account.name, details: account.details, balance: amountText(ledger.balance(accountId, today)),
                               type: account.type, statementDay: account.statementDay, dueDay: account.dueDay, billRounding: account.billRounding)
    }

    /// The form of a category, or (for none) of a new one of a `kind`: `expense` or `income`.
    func category(_ categoryId: String?, kind: String) -> CategoryFormView? {
        guard let categoryId else {
            return CategoryFormView(editing: false, kind: kind == "income" ? "income" : "expense", name: "", icon: nil, iconFixed: false, tint: nil)
        }
        guard let category = ledger.accounts[categoryId], Ledger.isCategoryRoot(ledger.root(categoryId)) else { return nil }
        let builtIn = category.parentId == nil
        return CategoryFormView(editing: true, kind: ledger.root(categoryId) == "Income" ? "income" : "expense",
                                name: builtIn ? uncategorisedName : category.name, icon: builtIn ? EntryRows.uncategorised : category.icon,
                                iconFixed: builtIn, tint: category.tint)
    }

    func envelope(_ envelopeId: String) -> EnvelopeInfo? {
        guard let envelope = ledger.envelopes[envelopeId], envelope.systemKey == nil else { return nil }
        return EnvelopeInfo(id: envelope.id, name: envelope.name, details: envelope.details)
    }

    /// What making one envelope part of another would do.
    func merge(_ envelopeId: String, into: String) -> EnvelopeMerge? {
        guard let source = ledger.envelopes[envelopeId], let target = ledger.envelopes[into] else { return nil }
        func held(_ id: String) -> Decimal { ledger.legs.filter { $0.envelopeId == id && $0.move.date <= today }.map(\.amount).total() }
        let on = ledger.legs.filter { $0.envelopeId == envelopeId }.map(\.move)
        // A move between the two says nothing once they are one: it goes.
        let between = Set(ledger.legs.filter { $0.envelopeId == into }.map(\.move.id))
        let moved = held(envelopeId), stays = held(into)
        return EnvelopeMerge(source: source.name, into: target.name, balanceMoved: amountText(moved), intoBalance: amountText(stays),
                             balanceAfter: amountText(moved + stays), entriesMoved: Set(on.compactMap(\.transactionId)).count,
                             fillsMoved: on.filter { $0.transactionId == nil && !between.contains($0.id) }.count)
    }

    /// Whether removing it closes it, because something is recorded on it, rather than deleting it.
    func categoryUsed(_ categoryId: String) -> Bool { !ledger.lines(on: categoryId).isEmpty }
    func envelopeUsed(_ envelopeId: String) -> Bool { ledger.legs.contains { $0.envelopeId == envelopeId } }

    /// The tags for the Add page's row: those usually on this payee's entries first, then the most recently used.
    func tags(_ payee: String) -> [String] {
        typealias Use = (name: String, uses: Int, last: String)
        func use(_ name: String, _ on: [KeptEntry]) -> Use? { on.map(\.date).max().map { (name, on.count, $0) } }
        let wanted = payee.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let theirs = ledger.tagUses.compactMap { name, on in use(name, on.filter { !wanted.isEmpty && $0.payee?.lowercased() == wanted }) }
        let all = ledger.tagUses.compactMap { use($0, $1) }
        let usual = theirs.sorted { a, b in a.uses != b.uses ? a.uses > b.uses : a.last != b.last ? a.last > b.last : inOrder(a.name, b.name) }
        let recent = all.sorted { a, b in a.last != b.last ? a.last > b.last : a.uses != b.uses ? a.uses > b.uses : inOrder(a.name, b.name) }
        return Array(grouped((usual + recent).map(\.name), by: { $0 }).map(\.key).prefix(BookForms.mostTags))
    }
}
