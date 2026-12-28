import Foundation

/// Of the days that have an entry, the one nearest to a stretch that has none: the latest before it, or else the earliest
/// after it, up to `today` (nil: any day). Nil when the stretch has one (services/ledger/account.py nearest).
func nearestDay(_ days: [String], _ first: String, _ last: String, today: String?) -> String? {
    let known = today.map { today in days.filter { $0 <= today } } ?? days
    if known.contains(where: { $0 >= first && $0 <= last }) { return nil }
    return known.filter { $0 < first }.max() ?? known.min()
}

/// The Transactions page and its filters (services/pages/transaction_rows.py month_list and filter_options).
struct ListPages {
    let ledger: Ledger
    let today: CalendarDay
    private var rows: EntryRows { EntryRows(ledger: ledger) }

    static let page = 25
    private static let mostAhead = 100
    private static let mostPayees = 300
    private static let systemPayees: Set<String> = ["Opening balance", "Balance adjustment"]

    func transactions(month: String? = nil, filter: ListFilter = ListFilter(), text: String = "", kind: String? = nil,
                      offset: Int = 0, limit: Int = ListPages.page) -> TransactionsView {
        let picked = CalendarDay.month(month, today: today)
        let current = picked == today.firstOfMonth
        let matches = matcher(filter, text.trimmingCharacters(in: .whitespacesAndNewlines), kind)
        let last = min(picked.lastOfMonth, today).iso
        let found = Array(ledger.entries.reversed().filter { $0.date >= picked.iso && $0.date <= last && matches($0) })
        let shown = wholeDays(found, from: offset, size: limit) { $0.date }.map(rows.row)
        let ahead = current && offset == 0
            ? ledger.entries.filter { $0.date > today.iso && matches($0) }.prefix(ListPages.mostAhead).map(rows.upcoming) : []
        return TransactionsView(
            month: picked.monthText, isCurrent: current, rows: shown, total: found.count,
            summary: narrowing(filter) ? summary(found) : nil, upcoming: ahead,
            upcomingTotal: ahead.isEmpty || ahead.contains { $0.kind == "income" } ? nil : total(ahead.map(\.amount)),
            applied: applied(filter), days: days(shown),
            nearest: found.isEmpty && wholeList(filter) && text.isEmpty && kind == nil
                ? nearestDay(ledger.entries.filter(matches).map(\.date), picked.iso, last, today: today.iso) : nil,
            months: offset == 0 ? monthBars(ledger.entries.filter(matches).map { ($0.date, counted($0, kind)) }, today: today) : [])
    }

    /// What an entry adds to its month's bar: its amount when it is of the `kind` asked for, spending without one.
    private func counted(_ entry: KeptEntry, _ kind: String?) -> Decimal {
        let lines = ledger.lines(of: entry.id)
        return kind != nil || rows.kind(lines) == "expense" ? lines.filter(\.debit).total() : 0
    }

    /// Everything, or all of one tag: a list with a page of its own, whose quiet month says where to go next.
    private func wholeList(_ filter: ListFilter) -> Bool {
        [filter.account, filter.category, filter.merchant].allSatisfy { ListPages.filled($0) == nil }
    }

    private func total(_ amounts: [String]) -> String { amountText(amounts.reduce(Decimal(0)) { $0 + amountValue($1) }) }

    /// What each day spent, for the days with more than one entry.
    private func days(_ shown: [TransactionRow]) -> [DayTotal] {
        var order: [String] = []
        let byDay = Dictionary(grouping: shown) { $0.date }
        for row in shown where order.last != row.date { order.append(row.date) }
        return order.compactMap { day in
            let on = byDay[day] ?? []
            let spent = on.filter { $0.kind == "expense" }
            return on.count > 1 && !spent.isEmpty ? DayTotal(date: day, spent: total(spent.map(\.amount))) : nil
        }
    }

    private static func filled(_ text: String?) -> String? {
        let text = text?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        return text.isEmpty ? nil : text
    }

    /// A tag as someone searching types it: "#Goa-Trip" is goa-trip.
    private static func tag(_ typed: String?) -> String? {
        filled(typed).flatMap { filled(String($0.drop { $0 == "#" }))?.lowercased() }
    }

    private func narrowing(_ filter: ListFilter) -> Bool {
        [filter.account, filter.category, filter.merchant].contains { ListPages.filled($0) != nil } || ListPages.tag(filter.tag) != nil
    }

    private func matcher(_ filter: ListFilter, _ text: String, _ kind: String?) -> (KeptEntry) -> Bool {
        let accounts = ListPages.filled(filter.account).map(ledger.subtree)
        let category = ListPages.filled(filter.category)
        let merchant = ListPages.filled(filter.merchant)?.lowercased()
        let tag = ListPages.tag(filter.tag)
        let rows = rows
        return { entry in
            let lines = ledger.lines(of: entry.id)
            if let accounts, !lines.contains(where: { accounts.contains($0.accountId) }) { return false }
            if let category, !lines.contains(where: { $0.accountId == category }) { return false }
            if let merchant, entry.payee?.lowercased() != merchant { return false }
            if let tag, !ledger.tags(of: entry.id).contains(tag) { return false }
            if let kind, rows.kind(lines) != kind { return false }
            return text.isEmpty || says(entry, lines, text)
        }
    }

    private func says(_ entry: KeptEntry, _ lines: [Line], _ text: String) -> Bool {
        ([entry.payee, entry.comment] + lines.map { ledger.accounts[$0.accountId]?.name })
            .contains { $0?.range(of: text, options: .caseInsensitive) != nil }
    }

    /// How many entries match and, when they all go one way, what they come to.
    private func summary(_ found: [KeptEntry]) -> FilterSummary {
        let all = found.map(rows.row)
        let kinds = Set(all.map(\.kind))
        let word = kinds.count == 1 ? ["expense": "spent", "income": "earned"][kinds.first!] ?? "" : ""
        return FilterSummary(count: all.count, total: word.isEmpty ? nil : total(all.map(\.amount)), word: word)
    }

    private func applied(_ filter: ListFilter) -> [AppliedFilter] {
        [
            ListPages.filled(filter.account).map { AppliedFilter(key: "account", label: "Account", name: ledger.name(of: $0)) },
            ListPages.filled(filter.category).map { AppliedFilter(key: "category", label: "Category", name: ledger.name(of: $0)) },
            ListPages.filled(filter.merchant).map { AppliedFilter(key: "merchant", label: "Merchant", name: $0) },
            ListPages.tag(filter.tag).map { AppliedFilter(key: "tag", label: "Tag", name: $0) },
        ].compactMap { $0 }
    }

    private func root(_ name: String) -> KeptAccount? { ledger.accounts.values.first { $0.parentId == nil && $0.name == name } }

    func filters() -> FilterOptions {
        var accounts: [FilterChoice] = []
        func place(_ account: KeptAccount) -> Int {
            AccountTypes.all.firstIndex(of: account.type ?? account.systemKey ?? "") ?? AccountTypes.all.count
        }
        func walk(_ parent: KeptAccount, _ depth: Int) {
            let under = (ledger.children[parent.id] ?? [])
                .filter { $0.contactId == nil && !AccountTypes.contactParents.contains($0.systemKey ?? "") }
                .sorted { place($0) != place($1) ? place($0) < place($1) : inOrder($0.name.lowercased(), $1.name.lowercased()) }
            for account in under {
                accounts.append(FilterChoice(id: account.id, name: account.name, sub: depth > 0 ? parent.name : ""))
                walk(account, depth + 1)
            }
        }
        for name in ["Assets", "Liabilities", "Equity"] { root(name).map { walk($0, 0) } }
        return FilterOptions(accounts: accounts, categories: categories(), merchants: payees())
    }

    /// Income's categories, then Expenses', by name; each root is that side's Uncategorised. Closed ones stay.
    private func categories() -> [FilterChoice] {
        ["Income", "Expenses"].flatMap { name -> [FilterChoice] in
            guard let root = root(name) else { return [] }
            return ((ledger.children[root.id] ?? []).map { FilterChoice(id: $0.id, name: $0.name, sub: "") }
                + [FilterChoice(id: root.id, name: uncategorisedName, sub: "")])
                .sorted { inOrder($0.name.lowercased(), $1.name.lowercased()) }
        }
    }

    /// Who was paid or paid you, most used first, one spelling each.
    func payees() -> [String] {
        let named = ledger.entries.compactMap(\.payee).filter { !$0.isEmpty && !ListPages.systemPayees.contains($0) }
        return Dictionary(grouping: named) { $0.lowercased() }
            .sorted { $0.value.count != $1.value.count ? $0.value.count > $1.value.count : inOrder($0.key, $1.key) }
            .prefix(ListPages.mostPayees)
            .map { $0.value.max(by: inOrder)! }
    }
}
