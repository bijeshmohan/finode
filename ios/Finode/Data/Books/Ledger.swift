import Foundation

// The rows of the person's books as the server's change feed gives them (docs/developer/reference/sync.md), one type a
// table. Days are "YYYY-MM-DD" and moments UTC to the microsecond, so both sort as text. The feed's columns are read
// with `Api.decoder`, which turns snake_case into these names.

struct KeptProfile: Codable, Equatable {
    var currency: String?
    var firstName: String?
    var lastName: String?
    var accountTypeOrder: String?
}

struct KeptAccount: Codable, Equatable {
    let id: String
    var name: String
    var details: String?
    var parentId: String?
    var type: String?
    var systemKey: String?
    var closedOn: String?
    var statementDay: Int?
    var dueDay: Int?
    var billRounding: String
    var contactId: String?
    var icon: String?
    var tint: String?
}

struct KeptEntry: Codable, Equatable {
    let id: String
    var date: String
    var payee: String?
    var comment: String?
    var relatedId: String?
    let createdVia: String?
    let updatedVia: String?
    let source: String?
    let created: String
}

struct KeptLine: Codable, Equatable {
    let id: String
    let transactionId: String
    let accountId: String
    var side: String
    var amount: String
    var postedOn: String?
    let created: String
}

struct KeptTag: Codable, Equatable {
    let id: String
    var name: String
}

struct KeptEntryTag: Codable, Equatable {
    let transactionId: String
    let tagId: String
}

/// An envelope; finode's own carry a `systemKey` (Credit Dues, Unallocated, and Inflow and Outflow, never shown).
struct KeptEnvelope: Codable, Equatable {
    let id: String
    var name: String
    var details: String?
    var systemKey: String?
    var closedOn: String?
}

/// A move in the budget: the one an entry causes (`transactionId`), or one the person made.
struct KeptMove: Codable, Equatable {
    let id: String
    let transactionId: String?
    var date: String
    let note: String?
    let created: String
}

struct KeptLeg: Codable, Equatable {
    let id: String
    let moveId: String
    var envelopeId: String
    var amount: String
}

struct KeptContact: Codable, Equatable {
    let id: String
    var name: String
    var email: String?
    var phone: String?
    var notes: String?
    var archivedAt: String?
}

/// What an entry was with a contact: a loan, a shared bill, a settlement…
struct KeptDealing: Codable, Equatable {
    let id: String
    var contactId: String
    let transactionId: String
    var purpose: String
    var direction: String
    let created: String
}

struct KeptObligation: Codable, Equatable {
    let id: String
    var contactId: String
    let sourceTransactionId: String
    var sourceType: String
    var direction: String
    var outside: Bool
    var originalAmount: String
    let created: String
}

struct KeptSettlement: Codable, Equatable {
    let id: String
    let obligationId: String
    let settlementTransactionId: String
    let amount: String
}

/// A bill shared with contacts.
struct KeptSplit: Codable, Equatable {
    let id: String
    let transactionId: String?
    let description: String
    let date: String
    let totalAmount: String
    /// `equal`, `exact`, `percentage` or `shares`.
    let splitMethod: String
}

/// What one person, or the owner (`isSelf`), is responsible for in a shared bill.
struct KeptShare: Codable, Equatable {
    let id: String
    let splitId: String
    let contactId: String?
    let isSelf: Bool
    let shareAmount: String
    /// The percentage, weight or amount it was worked out from; nil for an equal split.
    let shareValue: String?
    let created: String
}

/// Everything the pages read, at one revision.
struct Rows {
    var profile = KeptProfile()
    var accounts: [KeptAccount] = []
    var entries: [KeptEntry] = []
    var lines: [KeptLine] = []
    var tags: [KeptTag] = []
    var entryTags: [KeptEntryTag] = []
    var envelopes: [KeptEnvelope] = []
    var moves: [KeptMove] = []
    var legs: [KeptLeg] = []
    var contacts: [KeptContact] = []
    var dealings: [KeptDealing] = []
    var obligations: [KeptObligation] = []
    var settlements: [KeptSettlement] = []
    var splits: [KeptSplit] = []
    var shares: [KeptShare] = []
}

/// A move's part in one envelope: above zero into it, below zero out of it.
struct Leg {
    let move: KeptMove
    let envelopeId: String
    let amount: Decimal
}

/// A line of an entry with its amount read once.
struct Line {
    let accountId: String
    let entry: KeptEntry
    let debit: Bool
    let amount: Decimal
    /// The day the account posts it: a card bills by this, everything else by the entry's own date.
    let posted: String
    /// That day as it was given, when it is not the entry's own.
    let postedOn: String?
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

/// The four account types (services/ledger/account_types.py): the name, the icon, whether it is owed and in the budget.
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
/// the same rules as the server's (backend/finode/services), and shared/examples/worked holds both to the same answers.
final class Ledger: @unchecked Sendable {
    let rows: Rows
    let accounts: [String: KeptAccount]
    let children: [String: [KeptAccount]]
    /// Oldest first: by day, then by when it was recorded.
    let entries: [KeptEntry]
    let typeOrder: [String]
    let openingBalances: String?
    let currency: String?
    let entriesById: [String: KeptEntry]
    /// The entries with each tag, by the tag's name.
    let tagUses: [String: [KeptEntry]]
    let relatedTo: [String: [KeptEntry]]
    let envelopes: [String: KeptEnvelope]
    /// Every leg, oldest move first.
    let legs: [Leg]
    let contacts: [String: KeptContact]
    let dealingsOf: [String: [KeptDealing]]
    let dealingsWith: [String: [KeptDealing]]
    let obligations: [KeptObligation]
    let settlementsOf: [String: [KeptSettlement]]
    private let splits: [String: KeptSplit]
    private let shares: [String: [KeptShare]]
    private let byEntry: [String: [Line]]
    private let byAccount: [String: [Line]]
    private let tagsByEntry: [String: Set<String>]
    private let roots: [String: String]
    private let lock = NSLock()
    private var debitsByDay: [String: [String: Decimal]] = [:]

    init(_ rows: Rows) {
        self.rows = rows
        let accounts = Dictionary(rows.accounts.map { ($0.id, $0) }) { _, last in last }
        self.accounts = accounts
        children = Dictionary(grouping: rows.accounts.filter { $0.parentId != nil }) { $0.parentId! }
        entries = rows.entries.sorted { inOrder($0.date + $0.created + $0.id, $1.date + $1.created + $1.id) }
        currency = rows.profile.currency
        let entriesById = Dictionary(entries.map { ($0.id, $0) }) { _, last in last }
        var byEntry: [String: [Line]] = [:]
        var byAccount: [String: [Line]] = [:]
        for row in rows.lines.sorted(by: { inOrder($0.created + $0.id, $1.created + $1.id) }) {
            guard let entry = entriesById[row.transactionId] else { continue }
            let line = Line(accountId: row.accountId, entry: entry, debit: row.side == "debit",
                            amount: amountValue(row.amount), posted: row.postedOn ?? entry.date, postedOn: row.postedOn)
            byEntry[entry.id, default: []].append(line)
            byAccount[row.accountId, default: []].append(line)
        }
        self.byEntry = byEntry
        self.byAccount = byAccount
        let names = Dictionary(rows.tags.map { ($0.id, $0.name) }) { _, last in last }
        var tagged: [String: Set<String>] = [:]
        for tag in rows.entryTags { if let name = names[tag.tagId] { tagged[tag.transactionId, default: []].insert(name) } }
        tagsByEntry = tagged
        self.entriesById = entriesById
        var uses: [String: [KeptEntry]] = [:]
        for tag in rows.entryTags {
            if let name = names[tag.tagId], let entry = entriesById[tag.transactionId] { uses[name, default: []].append(entry) }
        }
        tagUses = uses
        relatedTo = Dictionary(grouping: entries.filter { $0.relatedId != nil }) { $0.relatedId! }
        envelopes = Dictionary(rows.envelopes.map { ($0.id, $0) }) { _, last in last }
        let byMove = Dictionary(grouping: rows.legs) { $0.moveId }
        legs = rows.moves.sorted { inOrder($0.date + $0.created + $0.id, $1.date + $1.created + $1.id) }
            .flatMap { move in (byMove[move.id] ?? []).map { Leg(move: move, envelopeId: $0.envelopeId, amount: amountValue($0.amount)) } }
        contacts = Dictionary(rows.contacts.map { ($0.id, $0) }) { _, last in last }
        let dealings = rows.dealings.sorted { inOrder($0.created + $0.id, $1.created + $1.id) }
        dealingsOf = Dictionary(grouping: dealings) { $0.transactionId }
        dealingsWith = Dictionary(grouping: dealings) { $0.contactId }
        obligations = rows.obligations.sorted { inOrder($0.created + $0.id, $1.created + $1.id) }
        settlementsOf = Dictionary(grouping: rows.settlements) { $0.obligationId }
        splits = Dictionary(rows.splits.compactMap { split in split.transactionId.map { ($0, split) } }) { _, last in last }
        shares = Dictionary(grouping: rows.shares.sorted { inOrder($0.created + $0.id, $1.created + $1.id) }) { $0.splitId }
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

    /// Whether the line waits for a category: it is on Expenses or Income itself.
    func isUnsorted(_ line: Line) -> Bool { isCategory(line) && accounts[line.accountId]?.parentId == nil }

    /// Who shares the bill an entry recorded; none for any other entry.
    func split(of entryId: String) -> KeptSplit? { splits[entryId] }

    func shares(of entryId: String) -> [KeptShare] { splits[entryId].flatMap { shares[$0.id] } ?? [] }

    /// Whether what was done with a contact is built on the entry, leaving out the purpose `but`. A gift is an ordinary
    /// entry that only names the person.
    func ownedByContacts(_ entryId: String, but: String) -> Bool {
        (dealingsOf[entryId] ?? []).contains { $0.purpose != "gift" && $0.purpose != but }
    }

    /// What an account is called apart from the others: a person has one inside the budget and one outside it.
    func name(of accountId: String) -> String {
        guard let account = accounts[accountId] else { return "?" }
        let outside = account.contactId != nil && account.type.map { !AccountTypes.budget.contains($0) } == true
        return outside ? "\(account.name) (outside the budget)" : account.name
    }

    /// The account's names from its root down, as "Liabilities:Credit:ICICI".
    func path(_ account: KeptAccount) -> String {
        account.parentId.flatMap { accounts[$0] }.map { path($0) + ":" + account.name } ?? account.name
    }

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

/// The items in groups, in the order each group first comes up.
func grouped<Item>(_ items: some Sequence<Item>, by key: (Item) -> String) -> [(key: String, items: [Item])] {
    var order: [String] = []
    var groups: [String: [Item]] = [:]
    for item in items {
        let key = key(item)
        if groups[key] == nil { order.append(key) }
        groups[key, default: []].append(item)
    }
    return order.map { ($0, groups[$0]!) }
}

extension Sequence where Element == Decimal {
    func total() -> Decimal { reduce(Decimal(0), +) }
}

extension Sequence where Element == Line {
    func total() -> Decimal { reduce(Decimal(0)) { $0 + $1.amount } }
}
