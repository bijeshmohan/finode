import Foundation

/// The books as files other programs read: a spreadsheet's CSV and a ledger journal, the same as the server's
/// (backend/finode/services/data/data.py, backend/finode/ledger/write.py).
struct Export {
    private let ledger: Ledger
    private let today: String
    private let lines: [String: [KeptLine]]
    private let entries: [KeptEntry]
    private let tags: [String: [String]]
    /// An account's names from its root down, each as one part of a journal's path.
    private let paths: [String: String]

    init(ledger: Ledger, today: CalendarDay) {
        self.ledger = ledger
        self.today = today.iso
        let rows = ledger.rows
        lines = Dictionary(grouping: rows.lines.sorted { a, b in
            if a.side != b.side { return a.side == "debit" }
            return (a.created, a.id) < (b.created, b.id)
        }, by: \.transactionId)
        entries = rows.entries.sorted { ($0.date, $0.created, $0.id) < ($1.date, $1.created, $1.id) }
        let names = Dictionary(rows.tags.map { ($0.id, $0.name) }) { a, _ in a }
        tags = Dictionary(grouping: rows.entryTags, by: \.transactionId).mapValues { $0.compactMap { names[$0.tagId] }.sorted() }
        let accounts = ledger.accounts
        paths = accounts.mapValues { account in
            var parts: [String] = [], at: KeptAccount? = account
            while let one = at {
                parts.insert(Export.oneLine(one.name.replacingOccurrences(of: ":", with: "-")), at: 0)
                at = one.parentId.flatMap { accounts[$0] }
            }
            return parts.joined(separator: ":")
        }
    }

    private func isCategory(_ account: KeptAccount) -> Bool {
        account.parentId != nil && Ledger.isCategoryRoot(ledger.root(account.id))
    }

    /// A byte order mark comes first: it makes Excel read the file as UTF-8.
    func csv() -> String {
        var out = "\u{FEFF}"
        func row(_ cells: [String]) { out += cells.map(Export.cell).joined(separator: ",") + "\r\n" }
        row(["date", "payee", "note", "tags", "account", "category", "debit", "credit"])
        for entry in entries {
            for line in lines[entry.id] ?? [] {
                guard let account = ledger.accounts[line.accountId] else { continue }
                let amount = amountText(amountValue(line.amount)), debit = line.side == "debit"
                row([entry.date, Export.noFormula(entry.payee), Export.noFormula(entry.comment), (tags[entry.id] ?? []).joined(separator: ", "),
                     paths[account.id] ?? "", isCategory(account) ? account.name : "", debit ? amount : "", debit ? "" : amount])
            }
        }
        return out
    }

    func journal() -> String {
        var out = ["; finode export, \(today)", ""]
        let named = ledger.accounts.values.filter { $0.parentId != nil && $0.systemKey == nil }
        for account in named.filter({ !isCategory($0) }).sorted(by: { Export.before(paths[$0.id]!, paths[$1.id]!) }) {
            out.append("account \(paths[account.id]!)" + (account.type.flatMap { AccountTypes.names[$0] }.map { "  ; kind: \($0)" } ?? ""))
            if let details = account.details, !details.isEmpty { out.append("    note \(Export.oneLine(details))") }
        }
        // Expenses before Income, each by name.
        for category in named.filter(isCategory).sorted(by: { Export.before(ledger.root($0.id) + "\u{1}" + $0.name, ledger.root($1.id) + "\u{1}" + $1.name) }) {
            out.append("account \(paths[category.id]!)" + (category.icon.map { "  ; icon: \($0)" } ?? ""))
        }
        if !named.isEmpty { out.append("") }
        for entry in entries {
            let on = lines[entry.id] ?? []
            if on.count < 2 { continue }
            // A ';' after a space would start a comment when the file is read back.
            let payee = Export.oneLine(entry.payee ?? "").replacingOccurrences(of: " ;", with: " ,")
            out.append(payee.isEmpty ? entry.date : "\(entry.date) \(payee)")
            let notes = [entry.comment, tags[entry.id].map { "tags: \($0.joined(separator: ", "))" }].compactMap { $0.map(Export.oneLine) }
            out += notes.filter { !$0.isEmpty }.map { "    ; \($0)" }
            let width = on.map { paths[$0.accountId]!.unicodeScalars.count }.max()!
            for line in on {
                let path = paths[line.accountId]!, amount = Export.two(line.side == "debit" ? amountValue(line.amount) : -amountValue(line.amount))
                let posted = line.postedOn.flatMap { $0 == entry.date ? nil : "  ; posted: \($0)" } ?? ""
                out.append("    \(path)\(Export.spaces(width - path.unicodeScalars.count))  \(Export.spaces(12 - amount.count))\(amount)\(posted)")
            }
            out.append("")
        }
        return out.joined(separator: "\n")
    }

    /// In the order of the letters' numbers, as the server sorts.
    private static func before(_ a: String, _ b: String) -> Bool { a.unicodeScalars.lexicographicallyPrecedes(b.unicodeScalars) }

    private static func spaces(_ count: Int) -> String { String(repeating: " ", count: max(0, count)) }

    private static func two(_ amount: Decimal) -> String {
        var exact = amount, rounded = Decimal()
        NSDecimalRound(&rounded, &exact, 2, .bankers)
        return amountText(rounded)
    }

    private static func oneLine(_ text: String) -> String { text.split(whereSeparator: \.isWhitespace).joined(separator: " ") }

    private static func cell(_ text: String) -> String {
        text.unicodeScalars.contains { ",\"\r\n".unicodeScalars.contains($0) } ? "\"\(text.replacingOccurrences(of: "\"", with: "\"\""))\"" : text
    }

    /// A spreadsheet would run a text that begins like a formula.
    private static func noFormula(_ text: String?) -> String {
        guard let text, let first = text.first, "=+-@".contains(first) else { return text ?? "" }
        return "'" + text
    }
}
