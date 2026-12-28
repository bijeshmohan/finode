import Foundation

/// Categories, and the entries that wait for a category or an envelope (services/ledger/categorise.py and
/// services/pages/categories_view.py).
struct SortingPages {
    let ledger: Ledger
    let today: CalendarDay
    let envelopePages: EnvelopePages
    private var rows: EntryRows { EntryRows(ledger: ledger) }

    private static let shown = 50
    private static let sharedBill = "expense"

    private func kind(_ line: Line) -> String { ledger.root(line.accountId) == "Income" ? "income" : "expense" }

    /// Spending adds with a debit, earning with a credit.
    private func signed(_ lines: [Line], _ kind: String) -> Decimal {
        lines.map { $0.debit == (kind == "expense") ? $0.amount : -$0.amount }.total()
    }

    /// What waits for a category on each entry: its lines on Expenses or Income themselves. An entry that is part of what
    /// was done with a contact waits for nothing, but for the owner's own share of a bill.
    private func uncategorised() -> [String: (kind: String, amount: Decimal)] {
        var found: [String: (kind: String, amount: Decimal)] = [:]
        for entry in ledger.entries {
            let lines = ledger.lines(of: entry.id).filter(ledger.isUnsorted)
            if lines.isEmpty || ledger.ownedByContacts(entry.id, but: SortingPages.sharedBill) { continue }
            let expenses = lines.filter { kind($0) == "expense" }, incomes = lines.filter { kind($0) == "income" }
            let spent = signed(expenses, "expense")
            found[entry.id] = spent != 0 || incomes.isEmpty ? ("expense", spent) : ("income", signed(incomes, "income"))
        }
        return found
    }

    func envelopes() -> EnvelopesView {
        envelopePages.envelopes(toSort: Set(envelopePages.waiting().keys).union(uncategorised().keys).count)
    }

    /// The entries to sort, newest first: each with what is in no envelope and what has no category.
    func toSort() -> ToSortView {
        let unfiled = envelopePages.waiting(), uncategorised = uncategorised()
        let waiting = Set(unfiled.keys).union(uncategorised.keys)
        let entries = ledger.entries.reversed().lazy.filter { waiting.contains($0.id) }.prefix(SortingPages.shown).map { entry in
            ToSortEntry(row: rows.row(entry), envelopeLeft: amountText(unfiled[entry.id] ?? 0),
                        categoryLeft: amountText(uncategorised[entry.id]?.amount ?? 0), kind: uncategorised[entry.id]?.kind ?? "none")
        }
        return ToSortView(count: waiting.count, envelopeTotal: amountText(unfiled.values.total()), uncategorised: uncategorised.count,
                          entries: Array(entries))
    }

    /// The open categories of one kind, by name.
    func categories(_ tab: String) -> CategoriesView {
        let kind = tab == "income" ? "income" : "expense"
        let root = kind == "income" ? "Income" : "Expenses"
        let open = ledger.accounts.values
            .filter { $0.parentId != nil && ledger.root($0.id) == root && $0.closedOn == nil }
            .sorted { inOrder($0.name.lowercased(), $1.name.lowercased()) }
        return CategoriesView(tab: kind, rows: open.map {
            CategoryRowRead(id: $0.id, name: $0.name, icon: $0.icon ?? EntryRows.uncategorised, tint: $0.tint, builtIn: false)
        })
    }

    /// A category's page for a month (Uncategorised is the root itself), or nil when there is no such category.
    func category(_ categoryId: String, month: String?) -> CategoryView? {
        guard let account = ledger.accounts[categoryId], Ledger.isCategoryRoot(ledger.root(categoryId)) else { return nil }
        let builtIn = account.parentId == nil
        let earning = ledger.root(categoryId) == "Income"
        let kind = earning ? "income" : "expense"
        let picked = earning ? CalendarDay.month(month, today: today) : month.flatMap { CalendarDay($0 + "-01") } ?? today.firstOfMonth
        let first = picked.iso, last = min(picked.lastOfMonth, today).iso
        let lines = Dictionary(grouping: ledger.lines(on: categoryId).filter { $0.entry.date >= first && $0.entry.date <= last }) { $0.entry.id }
        let found = lines.values.map { (entry: $0[0].entry, change: signed($0, kind)) }
            .sorted { inOrder($1.entry.date + $1.entry.created + $1.entry.id, $0.entry.date + $0.entry.created + $0.entry.id) }
        return CategoryView(
            id: account.id, builtIn: builtIn, closedOn: account.closedOn, canDelete: !builtIn && account.closedOn == nil,
            name: builtIn ? uncategorisedName : account.name,
            icon: builtIn ? EntryRows.uncategorised : account.icon ?? EntryRows.uncategorised, tint: builtIn ? nil : account.tint,
            kind: kind, month: picked.monthText,
            total: amountText(found.map(\.change).total()),
            entries: found.map { registerRow($0.entry, $0.change, earning) },
            nearest: nearestDay(ledger.lines(on: categoryId).map(\.entry.date), first, last, today: today.iso),
            months: monthBars(ledger.lines(on: categoryId).map { ($0.entry.date, signed([$0], kind)) }, today: today))
    }

    /// Signed as the money went: what was earned (or a refund of spending) came in, the rest went out.
    private func registerRow(_ entry: KeptEntry, _ change: Decimal, _ earning: Bool) -> RegisterRow {
        let names = ledger.lines(of: entry.id).filter { !ledger.isCategory($0) }.compactMap { ledger.accounts[$0.accountId]?.name }
        let payee = entry.payee ?? ""
        let into = (change > 0) == earning
        return RegisterRow(id: entry.id, date: entry.date, title: payee.isEmpty ? grouped(names) { $0 }.map(\.key).joined(separator: ", ") : payee,
                           sub: entry.comment ?? "", amount: amountText(abs(change)), balance: nil, inflow: into, outflow: !into,
                           icon: nil, tint: nil)
    }

    /// How an entry's expense or income is split across categories, and what still waits on the root.
    func split(_ entryId: String) -> CategorySplit {
        let lines = ledger.lines(of: entryId).filter(ledger.isCategory)
        if lines.isEmpty { return CategorySplit(kind: "none", total: "0.00", split: "0.00", left: "0.00", parts: [], editable: false) }
        let kinds = Set(lines.map(kind))
        let main = kinds.contains("expense") ? "expense" : "income"
        var reason: String?
        if kinds.count > 1 || lines.contains(where: { $0.debit != (main == "expense") }) {
            reason = "This entry mixes money in and out: change its categories on Edit."
        } else if ledger.ownedByContacts(entryId, but: SortingPages.sharedBill) {
            reason = "This is part of what you did with a contact: change it from their page."
        }
        let of = lines.filter { kind($0) == main }
        let total = signed(of, main)
        let parts = grouped(of) { $0.accountId }
            .compactMap { id, on in ledger.accounts[id].flatMap { $0.parentId == nil ? nil : (category: $0, amount: signed(on, main)) } }
            .enumerated().sorted { ($1.element.amount, $0.offset) < ($0.element.amount, $1.offset) }.map(\.element)
        let split = parts.map(\.amount).total()
        return CategorySplit(
            kind: main, total: amountText(total), split: amountText(split), left: amountText(total - split),
            parts: parts.map { CategoryPart(categoryId: $0.category.id, name: $0.category.name, icon: $0.category.icon ?? EntryRows.uncategorised,
                                            tint: $0.category.tint, amount: amountText($0.amount)) },
            editable: reason == nil, reason: reason)
    }
}
