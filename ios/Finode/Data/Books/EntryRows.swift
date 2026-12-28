import Foundation

/// How an entry reads in every list (services/pages/transaction_rows.py and services/ledger/row_icon.py): what it is called, its
/// second line, which way the money went, and the icon it leads with.
struct EntryRows {
    let ledger: Ledger

    private static let opening = "flag"
    private static let several = "layers"
    static let uncategorised = "circle-dashed"
    private static let contact = "user"
    private static let transfer = "arrow-left-right"
    private static let stockOpeningNote = "Initial account balance"

    private func name(_ line: Line) -> String {
        ledger.isUnsorted(line) ? uncategorisedName : ledger.accounts[line.accountId]?.name ?? "?"
    }
    private func isContact(_ line: Line) -> Bool { ledger.accounts[line.accountId]?.contactId != nil }
    private func isOpening(_ lines: [Line]) -> Bool {
        ledger.openingBalances.map { id in lines.contains { $0.accountId == id } } ?? false
    }

    /// Several lines as one piece: the name with the most money, then "(+N)" for the others.
    private func piece(_ lines: [Line], _ joint: String = "") -> LinePart? {
        var totals: [String: Decimal] = [:]
        for line in lines { totals[name(line), default: 0] += line.amount }
        let first = totals.min { a, b in
            a.value != b.value ? a.value > b.value : inOrder(a.key.lowercased(), b.key.lowercased())
        }
        guard let top = first?.key else { return nil }
        return LinePart(joint: joint, text: totals.count > 1 ? "\(top) (+\(totals.count - 1))" : top)
    }

    /// What a row is called without a payee, and its second line.
    func words(_ lines: [Line], payee: Bool, note: String?) -> (String, [LinePart]) {
        let debits = lines.filter(\.debit), credits = lines.filter { !$0.debit }
        var parts: [LinePart] = []
        let title: String
        if isOpening(lines) {
            parts = [piece((debits + credits).filter { $0.accountId != ledger.openingBalances })].compactMap { $0 }
            title = parts.first?.text ?? ""
        } else {
            let spent = debits.filter(ledger.isCategory), earned = credits.filter(ledger.isCategory)
            let into: LinePart?
            if !spent.isEmpty || !earned.isEmpty {
                let spending = spent.total() >= earned.total()
                let side = spending ? debits : credits, other = spending ? credits : debits
                let categories = side.filter(ledger.isCategory)
                let category = piece(categories)
                let several = Set(categories.map(name)).count > 1 ? category : nil
                let paidBy = piece(other.filter(isContact), " · paid by ")
                let shared = piece(side.filter(isContact), " · with ")
                into = spending ? category : piece(other.filter { !ledger.isCategory($0) })
                parts = (payee ? [several, paidBy, shared] : spending ? [paidBy, shared] : [several]).compactMap { $0 }
            } else {
                into = piece(debits, " to ")
                parts = (payee ? [piece(credits), into] : [piece(credits)]).compactMap { $0 }
            }
            title = into?.text ?? ""
        }
        if let note, !note.isEmpty { parts.append(LinePart(joint: " · ", text: note)) }
        if let first = parts.first, !first.joint.isEmpty {
            // The first piece drops the " · " before it but keeps its words: "With Anu", "Paid by Anu".
            var said = first.joint.hasPrefix(" · ") ? String(first.joint.dropFirst(3)) : first.joint
            if said.hasPrefix(" ") { said.removeFirst() }
            parts[0] = LinePart(joint: said.prefix(1).uppercased() + said.dropFirst(), text: first.text)
        }
        return (title, parts)
    }

    func kind(_ lines: [Line]) -> String {
        if lines.contains(where: { $0.debit && ledger.root($0.accountId) == "Expenses" }) { return "expense" }
        if lines.contains(where: { !$0.debit && ledger.root($0.accountId) == "Income" }) { return "income" }
        return "transfer"
    }

    /// The categories an entry is on; a root (not sorted yet) counts as one, whichever root it is.
    private func categories(_ lines: [Line]) -> [KeptAccount?] {
        var seen: Set<String> = []
        return lines.filter(ledger.isCategory)
            .map { line in ledger.accounts[line.accountId].flatMap { $0.parentId == nil ? nil : $0 } }
            .filter { seen.insert($0?.id ?? "").inserted }
    }

    func icon(_ lines: [Line]) -> String {
        if isOpening(lines) { return EntryRows.opening }
        let categories = categories(lines)
        if categories.count > 1 { return EntryRows.several }
        if let only = categories.first { return only?.icon ?? EntryRows.uncategorised }
        if lines.contains(where: isContact) { return EntryRows.contact }
        return lines.filter(\.debit).lazy
            .compactMap { ledger.accounts[$0.accountId]?.type.flatMap { AccountTypes.icons[$0] } }.first ?? EntryRows.transfer
    }

    func tint(_ lines: [Line]) -> String? {
        let categories = categories(lines)
        return categories.count == 1 ? categories[0]?.tint : nil
    }

    func row(_ entry: KeptEntry) -> TransactionRow {
        let lines = ledger.lines(of: entry.id)
        // An opening balance or adjustment says nothing with the stock note.
        let note = isOpening(lines) && entry.comment == EntryRows.stockOpeningNote ? nil : entry.comment
        let payee = entry.payee ?? ""
        let (unnamed, line) = words(lines, payee: !payee.isEmpty, note: note)
        return TransactionRow(id: entry.id, date: entry.date, title: payee.isEmpty ? unnamed : payee,
                              amount: amountText(lines.filter(\.debit).total()), kind: kind(lines), line: line,
                              icon: icon(lines), tint: tint(lines))
    }

    func upcoming(_ entry: KeptEntry) -> UpcomingRow {
        let r = row(entry)
        return UpcomingRow(id: r.id, date: r.date, title: r.title, line: r.line, amount: r.amount, kind: r.kind,
                           icon: r.icon ?? "", tint: r.tint)
    }
}

/// `size` items from `offset`, then on to the end of the last one's day: a day is never split between two pages.
func wholeDays<T>(_ items: [T], from offset: Int, size: Int, day: (T) -> String) -> [T] {
    var end = min(offset + size, items.count)
    guard offset < end else { return [] }
    while end < items.count, day(items[end]) == day(items[end - 1]) { end += 1 }
    return Array(items[offset..<end])
}
