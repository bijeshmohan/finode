import Foundation

/// The Accounts page and an account's own page (services/pages/accounts_view.py, AccountService.register_page).
struct AccountPages {
    let ledger: Ledger
    let today: CalendarDay
    private var rows: EntryRows { EntryRows(ledger: ledger) }

    static let page = 30
    private static let worthOrder = ["assets.cash", "assets.investment", "liabilities.cards", "liabilities.loan"]

    private func balance(_ accountId: String) -> Decimal { ledger.balance(accountId, today.iso) }

    private func card(_ account: KeptAccount) -> AccountCard {
        let type = account.type ?? ""
        return AccountCard(id: account.id, name: account.name, icon: AccountTypes.icons[type], balance: amountText(balance(account.id)),
                           owed: AccountTypes.owed(type), closed: account.closedOn != nil,
                           inBudget: AccountTypes.budget.contains(type))
    }

    func accounts() -> AccountsView {
        var totals: [String: Decimal] = [:]
        for account in ledger.accounts.values {
            if let key = account.systemKey, AccountTypes.all.contains(key) { totals[key] = balance(account.id) }
        }
        let own = Dictionary(grouping: ledger.accounts.values
            .filter { $0.type != nil && $0.contactId == nil }
            .sorted { inOrder($0.name.lowercased(), $1.name.lowercased()) }) { $0.type! }
        let kinds = ledger.typeOrder.map { type -> KindRow in
            let accounts = own[type] ?? []
            let total = totals[type] ?? 0
            let contacts = accounts.reduce(total) { $0 - balance($1.id) }
            return KindRow(type: type, name: AccountTypes.names[type]!, icon: AccountTypes.icons[type]!,
                           inBudget: AccountTypes.budget.contains(type), total: amountText(total),
                           owed: AccountTypes.owed(type), contacts: amountText(contacts),
                           allClosed: !accounts.isEmpty && accounts.allSatisfy { $0.closedOn != nil } && contacts == 0,
                           cards: accounts.map(card))
        }
        let cash = totals["assets.cash"] ?? 0, credit = totals["liabilities.cards"] ?? 0
        let outside = (totals["assets.investment"] ?? 0) - (totals["liabilities.loan"] ?? 0)
        let cards = kinds.flatMap(\.cards)
        return AccountsView(
            netWorth: amountText(cash - credit + outside),
            netWorthLines: AccountPages.worthOrder.map {
                NetWorthLine(key: $0, name: AccountTypes.names[$0]!, amount: amountText(totals[$0] ?? 0), owed: AccountTypes.owed($0))
            },
            inAccounts: amountText(cash), owedOnCards: amountText(credit), inBudget: amountText(cash - credit),
            outsideBudget: amountText(outside), kinds: kinds,
            hasClosed: cards.contains(where: \.closed))
    }

    /// One entry on an account's page: what it changed there and the balance it left.
    private struct Change {
        let entry: KeptEntry
        let amount: Decimal
        let balance: Decimal
        let posted: String
    }

    /// Every entry on the accounts, oldest first.
    private func changes(_ inside: Set<String>, byDebit: Bool) -> [Change] {
        let byEntry = Dictionary(grouping: inside.flatMap(ledger.lines(on:))) { $0.entry.id }
        var running = Decimal(0)
        return byEntry.values
            .sorted { a, b in
                let (x, y) = (a[0].entry, b[0].entry)
                return inOrder(x.date + x.created + x.id, y.date + y.created + y.id)
            }
            .map { lines in
                let entry = lines[0].entry
                let change = lines.reduce(Decimal(0)) { $1.debit == byDebit ? $0 + $1.amount : $0 - $1.amount }
                running += change
                return Change(entry: entry, amount: change, balance: running, posted: max(lines.map(\.posted).max()!, entry.date))
            }
    }

    private func once(_ names: [String]) -> [String] {
        var seen: Set<String> = []
        return names.filter { seen.insert($0).inserted }
    }

    /// The names on the other side of an entry, each once.
    private func counters(_ lines: [Line], _ inside: Set<String>) -> String {
        once(lines.filter { !inside.contains($0.accountId) }.map { line in
            let account = ledger.accounts[line.accountId]
            return ledger.isCategory(line) && account?.parentId == nil ? uncategorisedName : account?.name ?? "?"
        }).joined(separator: ", ")
    }

    private func registerRow(_ change: Change, _ inside: Set<String>, _ root: String) -> RegisterRow {
        let entry = change.entry
        let lines = ledger.lines(of: entry.id)
        let counter = counters(lines, inside)
        let own = inside.count > 1
            ? once(lines.filter { inside.contains($0.accountId) }.compactMap { ledger.accounts[$0.accountId]?.name }) : []
        // Money coming in, as the page marks it: what raises an asset, or lowers what is owed.
        let into = (root == "Assets" && change.amount > 0) || (root == "Liabilities" && change.amount < 0)
        let payee = entry.payee ?? ""
        let moved = !payee.isEmpty && !counter.isEmpty && counter != openingBalancesName && !lines.contains(where: ledger.isCategory)
        let route = moved ? [(into ? "From " : "To ") + counter] : []
        let note = [entry.comment ?? ""].filter { !$0.isEmpty }
        return RegisterRow(
            id: entry.id, date: entry.date,
            title: !payee.isEmpty ? payee : !counter.isEmpty ? counter : own.joined(separator: ", "),
            sub: (own + route + note).joined(separator: " · "), amount: amountText(abs(change.amount)),
            balance: amountText(change.balance), inflow: into, outflow: !into, icon: rows.icon(lines), tint: rows.tint(lines))
    }

    private func upcomingRow(_ change: Change, _ inside: Set<String>) -> UpcomingRow {
        let entry = change.entry
        let lines = ledger.lines(of: entry.id)
        let counter = counters(lines, inside)
        let payee = entry.payee ?? ""
        let sub = [payee.isEmpty ? "" : counter, entry.comment ?? ""].filter { !$0.isEmpty }.joined(separator: " · ")
        return UpcomingRow(
            id: entry.id, date: entry.date, title: payee.isEmpty ? counter : payee,
            line: sub.isEmpty ? [] : [LinePart(joint: "", text: sub)], amount: amountText(abs(change.amount)),
            kind: "transfer", icon: rows.icon(lines), tint: rows.tint(lines))
    }

    /// An account's page, or nil when there is no such account. A card with its bill days shows the billing cycle the
    /// day `cycle` falls in (the open one by default); any other account the month `month` (this one by
    /// default). At least `shown` of its entries, once more of them were asked for.
    func account(_ accountId: String, offset: Int = 0, shown atLeast: Int = 0, cycle: String? = nil, month: String? = nil) -> AccountView? {
        guard let account = ledger.accounts[accountId] else { return nil }
        let root = ledger.root(accountId)
        let opening = accountId == ledger.openingBalances
        let shelf = account.parentId == nil || account.systemKey != nil || ledger.children[accountId] != nil
        // An account a person made, or one of a person's: not a root, a type's parent, a shelf or Opening Balances.
        let ordinary = !shelf && !opening
        let open = account.closedOn == nil
        let contact = account.contactId != nil
        let inside = ledger.subtree(accountId)
        let all = changes(inside, byDebit: ledger.growsByDebit(accountId))

        let onCard = root == "Liabilities" && ordinary && open
        let lines = onCard ? ledger.lines(on: accountId) : []
        let bill = onCard ? Cards.bill(account, lines, today: today) : nil
        let shown = onCard ? Cards.cycle(account, lines, today: today, picked: cycle.flatMap { CalendarDay($0) }) : nil
        let byMonth = ordinary && shown == nil
        let picked = CalendarDay.month(month, today: today)
        let span: (first: String, last: String)? = shown.map { ($0.start, $0.end) }
            ?? (byMonth ? (picked.iso, picked.lastOfMonth.iso) : nil)

        let before = all.filter { $0.entry.date <= today.iso }
        let history = Array(before.reversed().filter { change in
            guard let span else { return true }
            let day = byMonth ? change.entry.date : change.posted
            return day >= span.first && day <= span.last
        })
        let upcoming = span.map { $0.last >= today.iso } ?? true ? all.filter { $0.entry.date > today.iso } : []
        let page = wholeDays(history, from: offset, size: max(AccountPages.page, atLeast)) { $0.entry.date }
        let oneWay = Set(upcoming.map { $0.amount > 0 }).count == 1

        return AccountView(
            id: account.id, name: account.name, details: account.details,
            badge: opening ? "system" : open ? nil : "closed", balance: amountText(balance(accountId)),
            sub: sub(account, root, shelf), bill: bill, cycle: shown, month: byMonth ? monthView(picked, before, owed: root == "Liabilities") : nil,
            total: history.count,
            billSoon: bill.map { amountValue($0.bill) > 0 && (0...Cards.dueSoonDays).contains($0.daysToDue) } ?? false,
            canSetDays: onCard && account.statementDay == nil && !contact,
            canEdit: ordinary && !contact, upcoming: upcoming.map { upcomingRow($0, inside) },
            upcomingTotal: oneWay ? amountText(upcoming.reduce(Decimal(0)) { $0 + abs($1.amount) }) : nil,
            entries: page.map { registerRow($0, inside, root) }, hasMore: offset + page.count < history.count,
            nextOffset: offset + page.count,
            nearest: span.flatMap { span in
                nearestDay(before.map { byMonth ? $0.entry.date : $0.posted }, span.first, span.last, today: nil)
            },
            months: byMonth && offset == 0 ? monthBars(before.map { ($0.entry.date, $0.amount) }, today: today, running: true) : [])
    }

    private func monthView(_ month: CalendarDay, _ before: [Change], owed: Bool) -> AccountMonth {
        let start = before.last { $0.entry.date < month.iso }?.balance ?? 0
        let within = before.filter { $0.entry.date >= month.iso && $0.entry.date <= month.lastOfMonth.iso }.map(\.amount)
        let into = within.filter { $0 > 0 }.reduce(Decimal(0), +)
        let out = -within.filter { $0 < 0 }.reduce(Decimal(0), +)
        let current = month == today.firstOfMonth
        return AccountMonth(month: month.monthText, current: current, owed: owed, opening: amountText(start),
                            closing: amountText(start + into - out), moneyIn: amountText(into), moneyOut: amountText(out),
                            next: current ? nil : month.months(1).monthText)
    }

    private func sub(_ account: KeptAccount, _ root: String, _ shelf: Bool) -> String {
        if let name = account.type.flatMap({ AccountTypes.names[$0] }) { return name }
        let owed = root == "Liabilities"
        let bare = !shelf || (account.parentId == nil && (Ledger.isCategoryRoot(root) || ledger.children[account.id] == nil))
        if bare { return owed ? "Other you owe" : "Other" }
        return owed ? "money I owe" : "money I own"
    }
}
