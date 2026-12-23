import Foundation

// The rows of the person's books as the server's change feed gives them (docs/developer/reference/sync.md), one type a
// table. Days are "YYYY-MM-DD" and moments UTC to the microsecond, so both sort as text. The feed's columns are read
// with `Api.decoder`, which turns snake_case into these names.

struct KeptProfile: Decodable {
    var accountTypeOrder: String?
}

struct KeptAccount: Decodable {
    let id: String
    let name: String
    let details: String?
    let parentId: String?
    let type: String?
    let systemKey: String?
    let closedOn: String?
    let statementDay: Int?
    let dueDay: Int?
    let billRounding: String
    let pinned: Bool
    let contactId: String?
    let icon: String?
    let tint: String?
}

struct KeptEntry: Decodable {
    let id: String
    let date: String
    let payee: String?
    let comment: String?
    let created: String
}

struct KeptLine: Decodable {
    let id: String
    let transactionId: String
    let accountId: String
    let side: String
    let amount: String
    let postedOn: String?
    let created: String
}

struct KeptTag: Decodable {
    let id: String
    let name: String
}

struct KeptEntryTag: Decodable {
    let transactionId: String
    let tagId: String
}

struct KeptLeg: Decodable {
    let envelopeId: String
    let amount: String
}

/// Everything the pages read, at one revision.
struct Rows {
    var profile = KeptProfile()
    var accounts: [KeptAccount] = []
    var entries: [KeptEntry] = []
    var lines: [KeptLine] = []
    var tags: [KeptTag] = []
    var entryTags: [KeptEntryTag] = []
}

/// A line of an entry with its amount read once.
struct Line {
    let accountId: String
    let entry: KeptEntry
    let debit: Bool
    let amount: Decimal
    /// The day the account posts it: a card bills by this, everything else by the entry's own date.
    let posted: String
}

/// An amount as the server writes it: two decimals, more only when it has them.
func amountText(_ value: Decimal) -> String {
    let text = NSDecimalNumber(decimal: value).description(withLocale: Locale(identifier: "en_US_POSIX"))
    guard let point = text.firstIndex(of: ".") else { return text + ".00" }
    let decimals = text.distance(from: point, to: text.endIndex) - 1
    return decimals < 2 ? text + "0" : text
}

func amountValue(_ text: String) -> Decimal {
    Decimal(string: text, locale: Locale(identifier: "en_US_POSIX")) ?? 0
}

/// Text in the order of its Unicode values, as the server and the Android app sort.
func inOrder(_ a: String, _ b: String) -> Bool { a.unicodeScalars.lexicographicallyPrecedes(b.unicodeScalars) }

/// The four account types (services/account_types.py): the name, the icon, whether it is owed and in the budget.
enum AccountTypes {
    static let all = ["assets.cash", "liabilities.cards", "assets.investment", "liabilities.loan"]
    static let names = ["assets.cash": "Cash", "liabilities.cards": "Credit", "assets.investment": "Reserve", "liabilities.loan": "Loan"]
    static let icons = ["assets.cash": "banknote", "liabilities.cards": "credit-card", "assets.investment": "trending-up", "liabilities.loan": "landmark"]
    static let budget: Set<String> = ["assets.cash", "liabilities.cards"]
    static let contactParents = Set(all.map { $0 + ".contacts" })
    static func owed(_ type: String) -> Bool { type.hasPrefix("liabilities.") }

    /// The person's own order; a type it leaves out comes after the rest.
    static func order(_ saved: String?) -> [String] {
        var keys: [String] = []
        for part in (saved ?? "").split(separator: ",").map(String.init) {
            let key = ["assets.bank", "assets.wallet"].contains(part) ? "assets.cash" : part
            if all.contains(key), !keys.contains(key) { keys.append(key) }
        }
        return keys + all.filter { !keys.contains($0) }
    }
}

let openingBalancesName = "Opening Balances"
/// What the Expenses and Income roots read as: money not sorted into a category yet.
let uncategorisedName = "Uncategorised"

/// The person's books in memory, never changed once made: a sync makes new ones. The pages are worked out from here by
/// the same rules as the server's (backend/finode/services), and backend/tests/worked holds both to the same answers.
final class Ledger: @unchecked Sendable {
    let accounts: [String: KeptAccount]
    let children: [String: [KeptAccount]]
    /// Oldest first: by day, then by when it was recorded.
    let entries: [KeptEntry]
    let typeOrder: [String]
    let openingBalances: String?
    private let byEntry: [String: [Line]]
    private let byAccount: [String: [Line]]
    private let tagsByEntry: [String: Set<String>]
    private let roots: [String: String]
    private let lock = NSLock()
    private var debitsByDay: [String: [String: Decimal]] = [:]

    init(_ rows: Rows) {
        let accounts = Dictionary(rows.accounts.map { ($0.id, $0) }) { _, last in last }
        self.accounts = accounts
        children = Dictionary(grouping: rows.accounts.filter { $0.parentId != nil }) { $0.parentId! }
        entries = rows.entries.sorted { inOrder($0.date + $0.created + $0.id, $1.date + $1.created + $1.id) }
        let entriesById = Dictionary(entries.map { ($0.id, $0) }) { _, last in last }
        var byEntry: [String: [Line]] = [:]
        var byAccount: [String: [Line]] = [:]
        for row in rows.lines.sorted(by: { inOrder($0.created + $0.id, $1.created + $1.id) }) {
            guard let entry = entriesById[row.transactionId] else { continue }
            let line = Line(accountId: row.accountId, entry: entry, debit: row.side == "debit",
                            amount: amountValue(row.amount), posted: row.postedOn ?? entry.date)
            byEntry[entry.id, default: []].append(line)
            byAccount[row.accountId, default: []].append(line)
        }
        self.byEntry = byEntry
        self.byAccount = byAccount
        let names = Dictionary(rows.tags.map { ($0.id, $0.name) }) { _, last in last }
        var tagged: [String: Set<String>] = [:]
        for tag in rows.entryTags { if let name = names[tag.tagId] { tagged[tag.transactionId, default: []].insert(name) } }
        tagsByEntry = tagged
        let roots = accounts.mapValues { account -> String in
            var current = account
            while let id = current.parentId, let parent = accounts[id] { current = parent }
            return current.name
        }
        self.roots = roots
        openingBalances = rows.accounts.first { $0.name == openingBalancesName && roots[$0.id] == "Equity" }?.id
        typeOrder = AccountTypes.order(rows.profile.accountTypeOrder)
    }

    func lines(of entryId: String) -> [Line] { byEntry[entryId] ?? [] }
    func lines(on accountId: String) -> [Line] { byAccount[accountId] ?? [] }
    func tags(of entryId: String) -> Set<String> { tagsByEntry[entryId] ?? [] }

    /// The name of the account's top-level account: Assets, Liabilities, Equity, Income or Expenses.
    func root(_ accountId: String) -> String { roots[accountId] ?? "" }

    /// A line on Expenses or Income: spending or earning, on a category or on none yet.
    func isCategory(_ line: Line) -> Bool { Ledger.isCategoryRoot(root(line.accountId)) }
    static func isCategoryRoot(_ name: String) -> Bool { name == "Expenses" || name == "Income" }

    /// The account and every account under it.
    func subtree(_ accountId: String) -> Set<String> {
        var found: Set<String> = [accountId]
        var waiting = [accountId]
        while let next = waiting.popLast() {
            for child in children[next] ?? [] where found.insert(child.id).inserted { waiting.append(child.id) }
        }
        return found
    }

    /// Whether the account grows with its debits (what is owned or spent) or its credits (what is owed or earned).
    func growsByDebit(_ accountId: String) -> Bool { ["Assets", "Expenses"].contains(root(accountId)) }

    /// Debits less credits on each account itself, up to a day.
    private func debits(_ today: String) -> [String: Decimal] {
        lock.lock()
        defer { lock.unlock() }
        if let known = debitsByDay[today] { return known }
        let sums = byAccount.mapValues { lines in
            lines.reduce(Decimal(0)) { sum, line in
                line.entry.date > today ? sum : line.debit ? sum + line.amount : sum - line.amount
            }
        }
        debitsByDay = [today: sums]
        return sums
    }

    /// What the account and those under it hold (or, for a liability, owe) on a day.
    func balance(_ accountId: String, _ today: String) -> Decimal {
        let own = debits(today)
        let sum = subtree(accountId).reduce(Decimal(0)) { $0 + (own[$1] ?? 0) }
        return growsByDebit(accountId) ? sum : -sum
    }
}

extension Sequence where Element == Line {
    func total() -> Decimal { reduce(Decimal(0)) { $0 + $1.amount } }
}
