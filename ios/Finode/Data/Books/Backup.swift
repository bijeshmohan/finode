import Foundation

/// Everything in the books, as finode's backup file (backend/finode/schemas/backup.py says what each part is): one made
/// here restores on the server, and the other way round.
struct Backup: Codable {
    struct Profile: Codable {
        var firstName: String?
        var lastName: String?
        var defaultCurrency: String
        var accountTypeOrder: [String]?
    }

    struct Account: Codable {
        var id: String
        var parentId: String?
        var name: String
        var details: String?
        var closedOn: String?
        var statementDay: Int?
        var dueDay: Int?
        var billRounding: String
        var type: String?
    }

    struct Category: Codable {
        var id: String
        var name: String
        var kind: String
        var closedOn: String?
        var icon: String?
        var tint: String?
    }

    struct Contact: Codable {
        var id: String
        var name: String
        var email: String?
        var phone: String?
        var notes: String?
        var archivedAt: String?
        var receivableAccount: String
        var payableAccount: String
        var receivableOutsideAccount: String?
        var payableOutsideAccount: String?
    }

    struct Dealing: Codable {
        var contact: String
        var transaction: String
        var purpose: String
        var direction: String
    }

    struct Obligation: Codable {
        var id: String
        var contact: String
        var transaction: String
        var sourceType: String
        var direction: String
        var amount: String
        var outside: Bool
    }

    struct Settlement: Codable {
        var obligation: String
        var transaction: String
        var amount: String
    }

    struct Split: Codable {
        var id: String
        var transaction: String?
        var description: String
        var date: String
        var totalAmount: String
        var splitMethod: String
        var status: String
        var shares: [Share]
    }

    struct Share: Codable {
        var contact: String?
        var isSelf: Bool
        var shareAmount: String
        var shareValue: String?
    }

    struct Entry: Codable {
        var id: String
        var date: String
        var payee: String?
        var comment: String?
        var createdVia: String?
        var updatedVia: String?
        var relatedId: String?
        var tags: [String]
        var source: String?
        var postings: [Line]
        var envelopes: [Part]
    }

    struct Line: Codable {
        var account: String
        var side: String
        var amount: String
        var category: String?
        var postedOn: String?
    }

    /// Above zero spent from the envelope, below zero given back to it.
    struct Part: Codable {
        var envelope: String
        var amount: String
    }

    struct Envelope: Codable {
        var id: String
        var name: String
        var details: String?
        var closedOn: String?
    }

    /// A side that is nil is Unallocated.
    struct Move: Codable {
        var date: String
        var fromEnvelopeId: String?
        var toEnvelopeId: String?
        var amount: String
        var note: String?
    }

    var format = Backup.format
    var version = Backup.version
    var exportedAt: String?
    var profile: Profile
    var accounts: [Account]
    var categories: [Category]
    var contacts: [Contact]
    var partyTransactions: [Dealing]
    var obligations: [Obligation]
    var settlements: [Settlement]
    var sharedExpenses: [Split]
    var transactions: [Entry]
    var envelopes: [Envelope]
    var creditEnvelopeId: String?
    var envelopeMoves: [Move]

    static let format = "finode-backup"
    /// The one version this app writes and reads; the server also reads the older ones.
    static let version = 10

    func file() throws -> Data { try Api.encoder.encode(self) }

    /// Throws `Refused` for a file that is not a backup, or not of this version.
    static func read(_ file: Data) throws -> Backup {
        struct Label: Decodable { let format: String; let version: Int }
        let noBackup = Refused("This is not a finode backup file.")
        guard let label = try? Api.decoder.decode(Label.self, from: file), label.format == format else { throw noBackup }
        if label.version > version { throw Refused("This backup is from a newer finode. Update the app, then try again.") }
        if label.version < version { throw Refused("This backup is from an older finode, which this app can't read.") }
        guard let backup = try? Api.decoder.decode(Backup.self, from: file) else { throw noBackup }
        return backup
    }
}

// MARK: Writing one

extension Rows {
    /// The books as a backup file, taken at `now`.
    func backup(now: Date) -> Backup {
        let ledger = Ledger(self)
        let own = Set(accounts.filter { $0.systemKey != nil }.map(\.id))
        let categories = accounts.filter { $0.parentId != nil && Ledger.isCategoryRoot(ledger.root($0.id)) }
        let sorted = Set(categories.map(\.id))

        /// finode's own parents are left out: what is under one is written under its root.
        func above(_ account: KeptAccount) -> String? {
            var id = account.parentId
            while let here = id, own.contains(here) { id = ledger.accounts[here]?.parentId }
            return id
        }

        return Backup(
            exportedAt: ISO8601DateFormatter().string(from: now),
            profile: .init(firstName: profile.firstName, lastName: profile.lastName, defaultCurrency: profile.currency ?? "INR",
                           accountTypeOrder: ledger.typeOrder),
            accounts: accounts.filter { !own.contains($0.id) && !sorted.contains($0.id) }.map {
                let outside = $0.contactId != nil && $0.type.map(AccountTypes.budget.contains) == false
                return .init(id: $0.id, parentId: above($0), name: outside ? "\($0.name) (outside)" : $0.name, details: $0.details,
                             closedOn: $0.closedOn, statementDay: $0.statementDay, dueDay: $0.dueDay, billRounding: $0.billRounding,
                             type: $0.contactId == nil ? $0.type : nil)
            },
            categories: categories.map {
                .init(id: $0.id, name: $0.name, kind: ledger.root($0.id) == "Income" ? "income" : "expense", closedOn: $0.closedOn,
                      icon: $0.icon, tint: $0.tint)
            },
            contacts: backupContacts(),
            partyTransactions: dealings.map { .init(contact: $0.contactId, transaction: $0.transactionId, purpose: $0.purpose, direction: $0.direction) },
            obligations: ledger.obligations.map {
                .init(id: $0.id, contact: $0.contactId, transaction: $0.sourceTransactionId, sourceType: $0.sourceType,
                      direction: $0.direction, amount: $0.originalAmount, outside: $0.outside)
            },
            settlements: settlements.map { .init(obligation: $0.obligationId, transaction: $0.settlementTransactionId, amount: $0.amount) },
            sharedExpenses: backupSplits(),
            transactions: backupEntries(ledger, sorted),
            envelopes: envelopes.filter { $0.systemKey == nil }.map { .init(id: $0.id, name: $0.name, details: $0.details, closedOn: $0.closedOn) },
            creditEnvelopeId: envelopes.first { $0.systemKey == "credit" }?.id,
            envelopeMoves: backupMoves())
    }

    private func backupContacts() -> [Backup.Contact] {
        let theirs = Dictionary(grouping: accounts.filter { $0.contactId != nil }) { $0.contactId! }
        return contacts.map { contact in
            func account(_ type: String) -> String? { theirs[contact.id]?.first { $0.type == type }?.id }
            return .init(id: contact.id, name: contact.name, email: contact.email, phone: contact.phone, notes: contact.notes,
                         archivedAt: contact.archivedAt, receivableAccount: account("assets.cash") ?? "",
                         payableAccount: account("liabilities.cards") ?? "", receivableOutsideAccount: account("assets.investment"),
                         payableOutsideAccount: account("liabilities.loan"))
        }
    }

    private func backupSplits() -> [Backup.Split] {
        let shares = Dictionary(grouping: shares.sorted { inOrder($0.created + $0.id, $1.created + $1.id) }) { $0.splitId }
        return splits.map { split in
            .init(id: split.id, transaction: split.transactionId, description: split.description, date: split.date,
                  totalAmount: split.totalAmount, splitMethod: split.splitMethod, status: split.transactionId == nil ? "draft" : "confirmed",
                  shares: (shares[split.id] ?? []).map { .init(contact: $0.contactId, isSelf: $0.isSelf, shareAmount: $0.shareAmount, shareValue: $0.shareValue) })
        }
    }

    private func backupEntries(_ ledger: Ledger, _ categories: Set<String>) -> [Backup.Entry] {
        let lines = Dictionary(grouping: lines.sorted { inOrder($0.created + $0.id, $1.created + $1.id) }) { $0.transactionId }
        let finodes = Set(envelopes.filter { $0.systemKey != nil }.map(\.id))
        let spent = Dictionary(grouping: ledger.legs.filter { $0.move.transactionId != nil && !finodes.contains($0.envelopeId) }) { $0.move.transactionId! }
        return ledger.entries.map { entry in
            let own = lines[entry.id] ?? []
            return .init(
                id: entry.id, date: entry.date, payee: entry.payee, comment: entry.comment, createdVia: entry.createdVia,
                updatedVia: entry.updatedVia, relatedId: entry.relatedId, tags: ledger.tags(of: entry.id).sorted(by: inOrder), source: entry.source,
                postings: (own.filter { $0.side == "debit" } + own.filter { $0.side != "debit" }).map {
                    let category = categories.contains($0.accountId) ? $0.accountId : nil
                    let account = category.flatMap { ledger.accounts[$0]?.parentId } ?? $0.accountId
                    return .init(account: account, side: $0.side, amount: $0.amount, category: category, postedOn: $0.postedOn)
                },
                envelopes: (spent[entry.id] ?? []).map { .init(envelope: $0.envelopeId, amount: amountText(-$0.amount)) })
        }
    }

    private func backupMoves() -> [Backup.Move] {
        let unallocated = envelopes.first { $0.systemKey == "unallocated" }?.id
        let legs = Dictionary(grouping: legs) { $0.moveId }
        return moves.filter { $0.transactionId == nil }.sorted { inOrder($0.date + $0.created + $0.id, $1.date + $1.created + $1.id) }.compactMap { move in
            guard let into = legs[move.id]?.first(where: { amountValue($0.amount) > 0 }),
                  let out = legs[move.id]?.first(where: { amountValue($0.amount) < 0 }) else { return nil }
            func end(_ leg: KeptLeg) -> String? { leg.envelopeId == unallocated ? nil : leg.envelopeId }
            return .init(date: move.date, fromEnvelopeId: end(out), toEnvelopeId: end(into), amount: into.amount, note: move.note)
        }
    }
}

// MARK: Reading one

extension Backup {
    private static let missing = Refused("This backup file is damaged: something in it is missing.")
    private static let uneven = Refused("This backup file is damaged: an entry in it doesn't add up.")

    /// The books the file holds, made anew at `now`. What finode makes itself (its accounts and envelopes, and what each
    /// entry moved in the budget) is made again, as the server does. Throws `Refused` when the file does not hold together.
    func rows(now: Date) throws -> Rows {
        let at = Changing(rows: Rows(), now: now, today: "")
        var made = 0
        /// Rows keep the order of the file.
        func next() -> String {
            made += 1
            return at.moment(made)
        }
        func need<Value>(_ value: Value?) throws -> Value {
            guard let value else { throw Backup.missing }
            return value
        }
        func number(_ text: String) throws -> Decimal { try need(Changing.value(text)) }

        var rows = Rows.new(currency: profile.defaultCurrency)
        rows.profile = KeptProfile(currency: profile.defaultCurrency, firstName: profile.firstName, lastName: profile.lastName,
                                   accountTypeOrder: profile.accountTypeOrder?.joined(separator: ","))
        // The file's id for a root is not this phone's.
        let roots = try place(accountsIn: &rows, need)
        let finodes = Dictionary(uniqueKeysWithValues: rows.envelopes.map { ($0.systemKey ?? "", $0.id) })
        rows.envelopes += envelopes.map { KeptEnvelope(id: $0.id, name: $0.name, details: $0.details, closedOn: $0.closedOn) }
        rows.contacts = contacts.map { KeptContact(id: $0.id, name: $0.name, email: $0.email, phone: $0.phone, notes: $0.notes, archivedAt: $0.archivedAt) }

        let accounts = Set(rows.accounts.map(\.id)), held = Set(rows.envelopes.map(\.id))
        let contactIds = Set(contacts.map(\.id)), owed = Set(obligations.map(\.id)), there = Set(transactions.map(\.id))
        func known(_ id: String, _ ids: Set<String>) throws -> String { try need(ids.contains(id) ? id : nil) }
        func envelope(_ id: String?) throws -> String {
            guard let id else { return try need(finodes["unallocated"]) }
            return id == creditEnvelopeId ? try need(finodes["credit"]) : try known(id, held)
        }

        let budget = Changing(rows: rows, now: now, today: "")
        var tags: [String: KeptTag] = [:]
        func move(_ entry: String?, _ date: String, _ note: String?, _ parts: [Changing.Part]) {
            if parts.isEmpty { return }
            let move = KeptMove(id: newId(), transactionId: entry, date: date, note: note, created: next())
            rows.moves.append(move)
            rows.legs += parts.map { KeptLeg(id: newId(), moveId: move.id, envelopeId: $0.id, amount: amountText($0.amount)) }
        }
        for entry in transactions {
            rows.entries.append(KeptEntry(
                id: entry.id, date: entry.date, payee: entry.payee, comment: entry.comment, relatedId: entry.relatedId.flatMap { there.contains($0) ? $0 : nil },
                createdVia: entry.createdVia, updatedVia: entry.updatedVia, source: entry.source, created: next()))
            let own = try entry.postings.map {
                let account = $0.category ?? $0.account
                return KeptLine(id: newId(), transactionId: entry.id, accountId: try known(roots[account] ?? account, accounts), side: $0.side,
                                amount: amountText(try number($0.amount)), postedOn: $0.postedOn, created: next())
            }
            let total = own.map { $0.side == "debit" ? amountValue($0.amount) : -amountValue($0.amount) }.total()
            if own.count < 2 || total != 0 { throw Backup.uneven }
            rows.lines += own
            move(entry.id, entry.date, nil, try budget.legs(own, try entry.envelopes.map { (try envelope($0.envelope), try number($0.amount)) }))
            for name in Set(entry.tags) {
                let tag = tags[name] ?? KeptTag(id: newId(), name: name)
                tags[name] = tag
                rows.entryTags.append(KeptEntryTag(transactionId: entry.id, tagId: tag.id))
            }
        }
        rows.tags = Array(tags.values)
        for one in envelopeMoves {
            let amount = try number(one.amount)
            move(nil, one.date, one.note, [(try envelope(one.fromEnvelopeId), -amount), (try envelope(one.toEnvelopeId), amount)])
        }
        rows.dealings = try partyTransactions.map {
            KeptDealing(id: newId(), contactId: try known($0.contact, contactIds), transactionId: try known($0.transaction, there),
                        purpose: $0.purpose, direction: $0.direction, created: next())
        }
        rows.obligations = try obligations.map {
            KeptObligation(id: $0.id, contactId: try known($0.contact, contactIds), sourceTransactionId: try known($0.transaction, there),
                           sourceType: $0.sourceType, direction: $0.direction, outside: $0.outside,
                           originalAmount: amountText(try number($0.amount)), created: next())
        }
        rows.settlements = try settlements.map {
            KeptSettlement(id: newId(), obligationId: try known($0.obligation, owed), settlementTransactionId: try known($0.transaction, there),
                           amount: amountText(try number($0.amount)))
        }
        for split in sharedExpenses {
            rows.splits.append(KeptSplit(id: split.id, transactionId: try split.transaction.map { try known($0, there) }, description: split.description,
                                         date: split.date, totalAmount: split.totalAmount, splitMethod: split.splitMethod))
            rows.shares += try split.shares.map {
                KeptShare(id: newId(), splitId: split.id, contactId: try $0.contact.map { try known($0, contactIds) }, isSelf: $0.isSelf,
                          shareAmount: $0.shareAmount, shareValue: $0.shareValue, created: next())
            }
        }
        return rows
    }

    /// Puts the file's accounts, categories and contacts' accounts under finode's own; gives the root each of its roots is.
    private func place(accountsIn rows: inout Rows, _ need: (String?) throws -> String) throws -> [String: String] {
        let own = rows.accounts
        func root(_ name: String) throws -> String { try need(own.first { $0.parentId == nil && $0.name == name }?.id) }
        func parent(_ type: String) throws -> String { try need(own.first { $0.systemKey == type }?.id) }
        var roots: [String: String] = [:]
        for account in accounts where account.parentId == nil { roots[account.id] = try root(account.name) }

        let theirs = Set(contacts.flatMap { [$0.receivableAccount, $0.payableAccount, $0.receivableOutsideAccount, $0.payableOutsideAccount] })
        for account in accounts where !theirs.contains(account.id) {
            guard let above = account.parentId else { continue }
            rows.accounts.append(KeptAccount(
                id: account.id, name: account.name, details: account.details, parentId: try account.type.map(parent) ?? need(roots[above]),
                type: account.type, closedOn: account.closedOn, statementDay: account.statementDay, dueDay: account.dueDay,
                billRounding: account.billRounding))
        }
        for category in categories {
            rows.accounts.append(KeptAccount(
                id: category.id, name: category.name, parentId: try root(category.kind == "income" ? "Income" : "Expenses"),
                closedOn: category.closedOn, billRounding: "none", icon: category.icon ?? "tag", tint: category.tint))
        }
        if contacts.isEmpty { return roots }
        for type in AccountTypes.all {
            let above = Dealings.contactsParent(type, under: try parent(type))
            rows.accounts.append(above)
            for contact in contacts {
                let ids = ["assets.cash": contact.receivableAccount, "liabilities.cards": contact.payableAccount,
                           "assets.investment": contact.receivableOutsideAccount, "liabilities.loan": contact.payableOutsideAccount]
                rows.accounts.append(KeptAccount(id: (ids[type] ?? nil) ?? newId(), name: contact.name, parentId: above.id, type: type,
                                                 billRounding: "none", contactId: contact.id))
            }
        }
        return roots
    }
}
