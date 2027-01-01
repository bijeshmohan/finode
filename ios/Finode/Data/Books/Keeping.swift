import Foundation

/// What the person does to their accounts, categories, envelopes and tags themselves, as `Changing` does it to entries
/// (services/ledger/account.py, services/ledger/category.py, services/budget/envelope.py).
struct Keeping {
    let rows: Rows
    let now: Date
    let today: String
    private let accounts: [String: KeptAccount]
    private var changing: Changing { Changing(rows: rows, now: now, today: today) }

    init(rows: Rows, now: Date, today: String) {
        self.rows = rows
        self.now = now
        self.today = today
        accounts = Dictionary(rows.accounts.map { ($0.id, $0) }) { _, last in last }
    }

    func make(_ action: BooksAction) throws -> Rows {
        switch action {
        case .addAccount(let id, let date, let entryId, let openingId, let account): return try add(id, account, date, entryId, openingId)
        case .changeAccount(let id, let date, let entryId, let openingId, let change): return try self.change(try mine(id), change, date, entryId, openingId)
        case .closeAccount(let id, let date): return try close(try mine(id), date)
        case .reopenAccount(let id):
            var account = try mine(id)
            account.closedOn = nil
            return put(account)
        case .deleteAccount(let id):
            let account = try mine(id)
            if rows.lines.contains(where: { $0.accountId == id }) { throw Refused("'\(account.name)' has entries, so it can't be deleted: close it instead!") }
            return without(account)
        case .addCategory(let id, let new):
            let root = new.kind == "income" ? "Income" : "Expenses"
            let name = try Keeping.clean(new.name)
            try checkCategory(name, root)
            return put(KeptAccount(id: id, name: name, parentId: try self.root(root), billRounding: "none", icon: new.icon, tint: new.tint))
        case .changeCategory(let id, let change):
            var found = try category(id)
            let name = try change.name.map { try Keeping.clean($0) } ?? found.name
            if name != found.name { try checkCategory(name, rootName(found), but: id) }
            found.name = name
            found.icon = change.icon ?? found.icon
            if change.sendsTint { found.tint = change.tint }
            return put(found)
        case .removeCategory(let id, let date):
            var found = try category(id)
            if !rows.lines.contains(where: { $0.accountId == id }) { return without(found) }
            if found.closedOn != nil { return rows }
            found.closedOn = date
            return put(found)
        case .reopenCategory(let id):
            var found = try category(id)
            found.closedOn = nil
            return put(found)
        case .addEnvelope(let id, let new):
            let name = try Keeping.clean(new.name)
            try checkEnvelope(name)
            return put(KeptEnvelope(id: id, name: name, details: try note(new.details)))
        case .changeEnvelope(let id, let change):
            var found = try envelope(id)
            let name = try change.name.map { try Keeping.clean($0) } ?? found.name
            if name != found.name { try checkEnvelope(name, but: id) }
            found.name = name
            found.details = try note(change.details) ?? found.details
            return put(found)
        case .removeEnvelope(let id, let date, let moveId): return try remove(try envelope(id), date, moveId)
        case .mergeEnvelope(let id, let into): return try merge(try envelope(id), try envelope(into))
        case .renameTag(let tag, let name): return try rename(tag, name)
        case .deleteTag(let name):
            let tag = try tag(name)
            var changed = rows
            changed.tags.removeAll { $0.id == tag.id }
            changed.entryTags.removeAll { $0.tagId == tag.id }
            return changed
        case .settings(let change):
            var changed = rows
            try changed.profile.take(change)
            return changed
        }
    }

    private func put(_ account: KeptAccount) -> Rows {
        var changed = without(account)
        changed.accounts.append(account)
        return changed
    }

    private func without(_ account: KeptAccount) -> Rows {
        var changed = rows
        changed.accounts.removeAll { $0.id == account.id }
        return changed
    }

    private func put(_ envelope: KeptEnvelope) -> Rows {
        var changed = rows
        changed.envelopes.removeAll { $0.id == envelope.id }
        changed.envelopes.append(envelope)
        return changed
    }

    private static let mostName = 40, mostNote = 200
    private static let lastDay = "2999-12-31"

    /// A name as it is kept (schemas/account.py clean_name).
    static func clean(_ typed: String, most: Int = mostName) throws -> String {
        let name = typed.trimmingCharacters(in: .whitespacesAndNewlines)
        let kinds = name.unicodeScalars.map(\.properties.generalCategory)
        if kinds.allSatisfy({ [.format, .spaceSeparator, .lineSeparator, .paragraphSeparator].contains($0) }) { throw Refused("name must not be empty!") }
        if kinds.contains(.control) { throw Refused("name must be on one line, without control characters!") }
        if name.contains(":") { throw Refused("name must not contain ':'!") }
        if kinds.count > most { throw Refused("a name can have at most \(most) letters!") }
        return name
    }

    private func note(_ text: String?) throws -> String? {
        if let text, text.unicodeScalars.count > Keeping.mostNote { throw Refused("a note can have at most \(Keeping.mostNote) letters!") }
        return text
    }

    // MARK: Accounts

    private func rootName(_ account: KeptAccount) -> String {
        var current = account
        while let id = current.parentId, let parent = accounts[id] { current = parent }
        return current.name
    }

    private func root(_ name: String) throws -> String {
        guard let id = rows.accounts.first(where: { $0.parentId == nil && $0.name == name })?.id else { throw Refused("account not found!") }
        return id
    }

    /// An account the person added. finode's own and contacts' are changed nowhere here.
    private func mine(_ id: String) throws -> KeptAccount {
        guard let account = accounts[id] else { throw Refused("account not found!") }
        if account.contactId != nil { throw Refused("'\(account.name)' belongs to a contact and can't be changed here: change the contact!") }
        if account.type == nil || account.systemKey != nil { throw Refused("'\(account.name)' is finode's own account!") }
        return account
    }

    private func amount(_ text: String) throws -> Decimal {
        guard let amount = Changing.value(text) else { throw Refused("the balance must be an amount!") }
        return amount
    }

    private func add(_ id: String, _ new: NewAccount, _ date: String, _ entryId: String, _ openingId: String) throws -> Rows {
        guard let parent = rows.accounts.first(where: { $0.systemKey == new.type }) else { throw Refused("choose the account's type!") }
        let account = KeptAccount(id: id, name: try Keeping.clean(new.name), details: try note(new.details), parentId: parent.id, type: new.type,
                                  statementDay: new.statementDay, dueDay: new.dueDay, billRounding: "none")
        try checkName(account)
        try checkDays(account)
        let entry = Entry(id: entryId, date: date, payee: "Opening balance", comment: "Initial account balance")
        return try post(put(account), account, try amount(new.balance), entry, openingId)
    }

    private func change(_ before: KeptAccount, _ change: AccountUpdate, _ date: String, _ entryId: String, _ openingId: String) throws -> Rows {
        var account = before
        account.name = try change.name.map { try Keeping.clean($0) } ?? before.name
        account.details = try note(change.details) ?? before.details
        account.statementDay = change.statementDay ?? before.statementDay
        account.dueDay = change.dueDay ?? before.dueDay
        account.billRounding = change.billRounding ?? before.billRounding
        if change.name != nil { try checkName(account) }
        if change.statementDay != nil || change.dueDay != nil { try checkDays(account) }
        let changed = put(account)
        guard let balance = change.balance else { return changed }
        if account.closedOn != nil { throw Refused("'\(account.name)' is closed: reopen it to change its balance!") }
        let entry = Entry(id: entryId, date: date, payee: "Balance adjustment", comment: "Result of direct account balance update")
        return try post(changed, account, try amount(balance) - held(account, date), entry, openingId)
    }

    /// Two accounts under one root may not read the same; contacts' stand apart.
    private func checkName(_ account: KeptAccount) throws {
        let wanted = account.name.lowercased()
        if wanted == "contacts" { throw Refused("'Contacts' is where finode keeps your contacts' accounts: pick another name!") }
        let root = rootName(account)
        let other = rows.accounts.first {
            $0.id != account.id && $0.parentId != nil && $0.systemKey == nil && $0.contactId == nil && $0.name.lowercased() == wanted && rootName($0) == root
        }
        if let other { throw Refused("\(root) already has an account called '\(other.name)'!") }
    }

    private func checkDays(_ account: KeptAccount) throws {
        if (account.statementDay == nil) != (account.dueDay == nil) { throw Refused("give both the statement day and the due day, or neither!") }
        if account.statementDay != nil, account.type != "liabilities.cards" { throw Refused("statement and due days belong to a Credit account!") }
    }

    private func owes(_ account: KeptAccount) -> Bool { account.type.map(AccountTypes.owed) == true }

    /// What the account holds, or for a card or a loan what is owed on it, on a day.
    private func held(_ account: KeptAccount, _ day: String) -> Decimal {
        let days = Dictionary(rows.entries.map { ($0.id, $0.date) }) { _, last in last }
        let sum = rows.lines.filter { $0.accountId == account.id && days[$0.transactionId, default: Keeping.lastDay] <= day }
            .map { $0.side == "debit" ? amountValue($0.amount) : -amountValue($0.amount) }.total()
        return owes(account) ? -sum : sum
    }

    private struct Entry {
        let id: String
        let date: String
        let payee: String
        let comment: String
    }

    /// Records what an account holds more (`amount` above zero) or less than the books say, against Opening Balances.
    private func post(_ rows: Rows, _ account: KeptAccount, _ amount: Decimal, _ entry: Entry, _ openingId: String) throws -> Rows {
        if amount == 0 { return rows }
        let equity = try root("Equity")
        var books = rows
        let opening = rows.accounts.first { $0.name == openingBalancesName && $0.parentId == equity }
            ?? KeptAccount(id: openingId, name: openingBalancesName, parentId: equity, billRounding: "none")
        if !rows.accounts.contains(opening) { books.accounts.append(opening) }
        let debit = (amount > 0) != owes(account)
        let lines = [(account.id, debit), (opening.id, !debit)].map { EntryRow(choice: $0.0, side: $0.1 ? "debit" : "credit", amount: amountText(abs(amount))) }
        let row = KeptEntry(id: entry.id, date: entry.date, payee: entry.payee, comment: entry.comment, relatedId: nil, createdVia: nil, updatedVia: nil,
                            source: nil, created: changing.moment(0))
        return try Changing(rows: books, now: now, today: today).own(row, lines)
    }

    private func close(_ account: KeptAccount, _ date: String) throws -> Rows {
        for day in [date, Keeping.lastDay] {
            let held = held(account, day)
            if held != 0 { throw Refused("'\(account.name)' still holds \(amountText(held)): move or spend it first, then close it!") }
        }
        if account.closedOn != nil { return rows }
        var closed = account
        closed.closedOn = date
        return put(closed)
    }

    // MARK: Categories

    private func category(_ id: String) throws -> KeptAccount {
        guard let found = accounts[id], Ledger.isCategoryRoot(rootName(found)) else { throw Refused("category not found!") }
        if found.parentId == nil { throw Refused("the built-in Uncategorised stays as it is") }
        return found
    }

    private func checkCategory(_ name: String, _ root: String, but: String? = nil) throws {
        let parent = try self.root(root)
        if let other = rows.accounts.first(where: { $0.parentId == parent && $0.id != but && $0.name.lowercased() == name.lowercased() }) {
            throw Refused("you already have a category called '\(other.name)'!")
        }
    }

    // MARK: Envelopes

    private func envelope(_ id: String) throws -> KeptEnvelope {
        guard let found = rows.envelopes.first(where: { $0.id == id && $0.systemKey == nil }) else { throw Refused("envelope not found!") }
        return found
    }

    private func checkEnvelope(_ name: String, but: String? = nil) throws {
        let same = rows.envelopes.filter { $0.id != but && $0.name.lowercased() == name.lowercased() }
        // Inflow and Outflow are never shown, so their names are free.
        if let own = same.first(where: { $0.systemKey == "unallocated" || $0.systemKey == "credit" }) {
            throw Refused("'\(own.name)' is finode's own envelope: choose another name!")
        }
        if let other = same.first(where: { $0.systemKey == nil }) { throw Refused("you already have an envelope called '\(other.name)'!") }
    }

    private func remove(_ envelope: KeptEnvelope, _ date: String, _ moveId: String) throws -> Rows {
        let legs = rows.legs.filter { $0.envelopeId == envelope.id }
        if legs.isEmpty {
            var changed = rows
            changed.envelopes.removeAll { $0.id == envelope.id }
            return changed
        }
        if envelope.closedOn != nil { return rows }
        let days = Dictionary(rows.moves.map { ($0.id, $0.date) }) { _, last in last }
        let held = legs.filter { days[$0.moveId, default: Keeping.lastDay] <= date }.map { amountValue($0.amount) }.total()
        var closed = envelope
        closed.closedOn = date
        var changed = put(closed)
        if held <= 0 { return changed }
        let back = try changing.own("unallocated")
        changed.moves.append(KeptMove(id: moveId, transactionId: nil, date: date, note: "Closed", created: changing.moment(0)))
        changed.legs.append(KeptLeg(id: newId(), moveId: moveId, envelopeId: envelope.id, amount: amountText(-held)))
        changed.legs.append(KeptLeg(id: newId(), moveId: moveId, envelopeId: back, amount: amountText(held)))
        return changed
    }

    /// Every leg of one envelope becomes the other's; where a move has both they are added up, and a move between the two
    /// says nothing any more and goes.
    private func merge(_ from: KeptEnvelope, _ into: KeptEnvelope) throws -> Rows {
        if from.id == into.id { throw Refused("an envelope cannot be merged into itself!") }
        if into.closedOn != nil { throw Refused("'\(into.name)' is closed: reopen it first!") }
        let touched = Set(rows.legs.filter { $0.envelopeId == from.id }.map(\.moveId))
        func joins(_ leg: KeptLeg) -> Bool { touched.contains(leg.moveId) && (leg.envelopeId == from.id || leg.envelopeId == into.id) }
        var changed = rows
        changed.envelopes.removeAll { $0.id == from.id }
        changed.legs.removeAll(where: joins)
        for (_, legs) in grouped(rows.legs.filter(joins), by: \.moveId) {
            let sum = legs.map { amountValue($0.amount) }.total()
            guard sum != 0, var kept = legs.first(where: { $0.envelopeId == into.id }) ?? legs.first else { continue }
            kept.envelopeId = into.id
            kept.amount = amountText(sum)
            changed.legs.append(kept)
        }
        let left = Set(changed.legs.map(\.moveId))
        changed.moves.removeAll { touched.contains($0.id) && !left.contains($0.id) }
        return changed
    }

    // MARK: Tags

    private func tag(_ name: String) throws -> KeptTag {
        let wanted = TagRules.clean(name)
        guard let tag = rows.tags.first(where: { $0.name == wanted }) else { throw Refused("no tag is called '\(wanted)'!") }
        return tag
    }

    private func rename(_ old: String, _ new: String) throws -> Rows {
        if !TagRules.isTag(new) {
            throw Refused("'\(new.trimmingCharacters(in: .whitespacesAndNewlines))' cannot be a tag: a tag starts with a letter, has only letters, digits and "
                + "single hyphens, does not end with a hyphen and is up to \(TagRules.maxLength) long!")
        }
        let name = TagRules.clean(new)
        if name == TagRules.clean(old) { throw Refused("that is already the tag's name!") }
        let tag = try tag(old)
        var changed = rows
        guard let other = rows.tags.first(where: { $0.name == name }) else {
            for i in changed.tags.indices where changed.tags[i].id == tag.id { changed.tags[i].name = name }
            return changed
        }
        // The name of another tag: the two become one, once on an entry that had both.
        let already = Set(rows.entryTags.filter { $0.tagId == other.id }.map(\.transactionId))
        changed.tags.removeAll { $0.id == tag.id }
        changed.entryTags.removeAll { $0.tagId == tag.id }
        changed.entryTags += rows.entryTags.filter { $0.tagId == tag.id && !already.contains($0.transactionId) }
            .map { KeptEntryTag(transactionId: $0.transactionId, tagId: other.id) }
        return changed
    }
}
