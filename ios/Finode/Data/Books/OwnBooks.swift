import Foundation

extension Mark {
    /// Where books that only this phone has stand: they follow no server's run of revisions.
    static let own = "own"
    var isOwn: Bool { epoch == Mark.own }
}

extension Rows {
    /// New books, as the server makes them for someone who signs up (`AccountService.ensure_roots`, `SYSTEM_ENVELOPES`).
    static func new(currency: String) -> Rows {
        let roots = ["Assets", "Liabilities", "Equity", "Income", "Expenses"].map {
            KeptAccount(id: newId(), name: $0, details: "System root account for \($0)", billRounding: "none")
        }
        let types = AccountTypes.all.map { type in
            KeptAccount(id: newId(), name: AccountTypes.names[type]!, details: "Your \(AccountTypes.names[type]!) accounts",
                        parentId: roots[AccountTypes.owed(type) ? 1 : 0].id, systemKey: type, billRounding: "none")
        }
        let envelopes = [
            ("inflow", "Inflow", "Money that came into the budget"), ("unallocated", "Unallocated", "Money not in an envelope yet"),
            ("outflow", "Outflow", "Money that left the budget"), ("credit", "Credit Dues", "Money kept for what you owe on credit"),
        ].map { KeptEnvelope(id: newId(), name: $0.1, details: $0.2, systemKey: $0.0) }
        return Rows(profile: KeptProfile(currency: currency), accounts: roots + types, envelopes: envelopes)
    }

    /// Whether the person has put anything in the books yet.
    var begun: Bool {
        let categories = Set(accounts.filter { $0.parentId == nil && Ledger.isCategoryRoot($0.name) }.map(\.id))
        return !entries.isEmpty || !moves.isEmpty || !contacts.isEmpty || envelopes.contains { $0.systemKey == nil }
            || accounts.contains { $0.type != nil || $0.parentId.map(categories.contains) == true }
    }
}

/// How much is in some books, for the person to tell two apart.
struct BooksSize: Equatable, Sendable {
    let accounts: Int
    let entries: Int
}

/// What books say, without the names their rows go by: the same for books restored from each other's backup.
struct Likeness: Equatable, Sendable {
    fileprivate let currency: String?
    fileprivate let accounts: [String]
    fileprivate let entries: [String]
    fileprivate let envelopes: [String]
    fileprivate let names: [String]
}

extension Rows {
    /// nil while nothing was put in the books.
    var size: BooksSize? {
        begun ? BooksSize(accounts: accounts.filter { $0.type != nil && $0.systemKey == nil && $0.contactId == nil }.count, entries: entries.count) : nil
    }

    var likeness: Likeness {
        func said(_ parts: String?...) -> String { parts.map { $0 ?? "" }.joined(separator: "\u{1F}") }
        let names = Dictionary(accounts.map { ($0.id, said($0.type, $0.contactId == nil ? "" : "contact", $0.name)) }, uniquingKeysWith: { a, _ in a })
        let lines = Dictionary(grouping: lines, by: \.transactionId)
            .mapValues { $0.map { said(names[$0.accountId], $0.side, "\(amountValue($0.amount))") as String }.sorted().joined(separator: "\u{1E}") }
        let held = Dictionary(grouping: legs, by: \.envelopeId).mapValues { $0.map { amountValue($0.amount) }.total() }
        return Likeness(
            currency: profile.currency,
            accounts: accounts.map { said(names[$0.id], $0.closedOn, $0.icon) }.sorted(),
            entries: entries.map { said($0.date, $0.payee, $0.comment, lines[$0.id]) }.sorted(),
            envelopes: envelopes.map { said($0.name, $0.closedOn, "\(held[$0.id] ?? 0)") }.sorted(),
            names: contacts.map(\.name).sorted() + tags.map(\.name).sorted())
    }
}

extension BookPages {
    /// The person's own settings, as the server tells them.
    var profile: ProfileRead {
        let kept = ledger.rows.profile
        return ProfileRead(defaultCurrency: kept.currency, firstName: kept.firstName, lastName: kept.lastName, accountTypeOrder: ledger.typeOrder)
    }
}

extension KeptProfile {
    private static let nameLength = 40

    /// Makes `change` to the settings (`ProfileUpdate` on the server): a blank name clears it.
    mutating func take(_ change: ProfileUpdate) throws {
        let names = [change.firstName, change.lastName].map { $0?.trimmingCharacters(in: .whitespacesAndNewlines) }
        if names.contains(where: { ($0?.count ?? 0) > Self.nameLength }) { throw Refused("a name can have at most \(Self.nameLength) letters!") }
        if let first = names[0] { firstName = first.isEmpty ? nil : first }
        if let last = names[1] { lastName = last.isEmpty ? nil : last }
        if let code = change.defaultCurrency { currency = code }
        if let order = change.accountTypeOrder { accountTypeOrder = order.joined(separator: ",") }
    }
}

/// A row of the books, and the feed's key of it (`StoredRow`).
protocol KeptRow: Codable, Equatable {
    var key: String { get }
}

private func plain(_ id: String) -> String { id.replacingOccurrences(of: "-", with: "") }

extension KeptProfile: KeptRow { var key: String { "profile" } }
extension KeptEntryTag: KeptRow { var key: String { "\(plain(transactionId)):\(plain(tagId))" } }
extension KeptAccount: KeptRow { var key: String { plain(id) } }
extension KeptEntry: KeptRow { var key: String { plain(id) } }
extension KeptLine: KeptRow { var key: String { plain(id) } }
extension KeptTag: KeptRow { var key: String { plain(id) } }
extension KeptEnvelope: KeptRow { var key: String { plain(id) } }
extension KeptMove: KeptRow { var key: String { plain(id) } }
extension KeptLeg: KeptRow { var key: String { plain(id) } }
extension KeptContact: KeptRow { var key: String { plain(id) } }
extension KeptDealing: KeptRow { var key: String { plain(id) } }
extension KeptObligation: KeptRow { var key: String { plain(id) } }
extension KeptSettlement: KeptRow { var key: String { plain(id) } }
extension KeptSplit: KeptRow { var key: String { plain(id) } }
extension KeptShare: KeptRow { var key: String { plain(id) } }
