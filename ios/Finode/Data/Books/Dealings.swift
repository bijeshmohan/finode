import Foundation

/// What the person does with others, as `Changing` does it to entries: who they are, money lent, borrowed, paid back or
/// let go, bills and income shared (services/contacts and services/entries/entry.py). A person is never owed both ways on
/// the same side of the budget's edge: what saves something owed ends by evening it out, and what undoes it first undoes
/// that.
struct Dealings {
    private var rows: Rows
    private let now: Date
    private let today: String
    private var step = 0

    static let receivable = "receivable"
    static let payable = "payable"
    private static let mostName = 30
    private static let saved = Refused("this was already saved: check it before saving it again!")
    private static let paidBack = Refused("something was paid back against this: reverse that first!")
    private static let withAContact = "money moved to or from a contact inside the budget"
    private static let lent: Set<String> = ["loan", "borrowing"]

    init(rows: Rows, now: Date, today: String) {
        self.rows = rows
        self.now = now
        self.today = today
    }

    /// What is made one after another here is so in its moments too.
    private mutating func writing() -> Changing {
        defer { step += 1 }
        return Changing(rows: rows, now: now.addingTimeInterval(Double(step) * 0.00005), today: today)
    }

    private mutating func moment(_ place: Int = 0) -> String { writing().moment(place) }

    mutating func make(_ action: ContactsAction) throws -> Rows {
        switch action {
        case .add(let id, let contact): try add(id, contact)
        case .change(let id, let change): try self.change(try contact(id), change)
        case .archive(let id): try archive(try contact(id))
        case .restore(let id):
            var found = try contact(id)
            found.archivedAt = nil
            put(found)
        case .remove(let id): try remove(try contact(id))
        case .open(let id, let contact, let openingId, let opening): try open(id, try active(contact), opening, openingId)
        case .changeOpening(let id, _, let change): try self.change(opening: id, change)
        case .settle(let id, let who, let form):
            let contact = try active(who)
            let money = Money(sent: form.direction == "sent", amount: try amount(form.amount), date: form.date, accountId: try own(form.accountId),
                              description: detail(form.description), outside: form.outside == true)
            try settle(id, contact, money, excess: nil)
        case .forgive(let id, let contact, let form): try forgive(id, try active(contact), form)
        }
        return rows
    }

    // MARK: The contacts themselves

    private func contact(_ id: String) throws -> KeptContact {
        guard let found = rows.contacts.first(where: { $0.id == id }) else { throw Refused("contact not found!") }
        return found
    }

    private func active(_ id: String) throws -> KeptContact {
        let found = try contact(id)
        if found.archivedAt != nil { throw Refused("'\(found.name)' is archived: restore the contact first!") }
        return found
    }

    private mutating func put(_ contact: KeptContact) {
        rows.contacts.removeAll { $0.id == contact.id }
        rows.contacts.append(contact)
    }

    private func accounts(of contactId: String) -> [KeptAccount] { rows.accounts.filter { $0.contactId == contactId } }

    /// The person's account that holds what they owe (`receivable`) or are owed, inside the budget or outside it.
    private func account(_ contact: KeptContact, receivable: Bool, outside: Bool) throws -> String {
        let type = receivable ? (outside ? "assets.investment" : "assets.cash") : (outside ? "liabilities.loan" : "liabilities.cards")
        guard let found = accounts(of: contact.id).first(where: { $0.type == type }) else { throw Refused("account not found!") }
        return found.id
    }

    private func root(_ name: String) throws -> KeptAccount {
        guard let found = rows.accounts.first(where: { $0.parentId == nil && $0.name == name }) else { throw Refused("account not found!") }
        return found
    }

    private func check(name: String, but id: String? = nil) throws {
        if let other = rows.contacts.first(where: { $0.id != id && $0.name.lowercased() == name.lowercased() }) {
            throw Refused("you already have a contact called '\(other.name)'!")
        }
    }

    private func detail(_ text: String?) -> String? {
        let tidy = (text ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        return tidy.isEmpty ? nil : tidy
    }

    /// What holds the contacts' accounts of a type, made with the first person.
    static func contactsParent(_ type: String, under typeId: String) -> KeptAccount {
        KeptAccount(id: newId(), name: "Contacts", details: AccountTypes.owed(type) ? "What you owe your contacts" : "What your contacts owe you",
                    parentId: typeId, systemKey: "\(type).contacts", billRounding: "none")
    }

    private mutating func add(_ id: String, _ new: NewContact) throws {
        let name = try Keeping.clean(new.name, most: Dealings.mostName)
        try check(name: name)
        put(KeptContact(id: id, name: name, email: detail(new.email), phone: detail(new.phone), notes: detail(new.notes), archivedAt: nil))
        for type in AccountTypes.all {
            let key = "\(type).contacts"
            let parent: KeptAccount
            if let there = rows.accounts.first(where: { $0.systemKey == key }) {
                parent = there
            } else {
                guard let above = rows.accounts.first(where: { $0.systemKey == type }) else { throw Refused("account not found!") }
                parent = Dealings.contactsParent(type, under: above.id)
                rows.accounts.append(parent)
            }
            rows.accounts.append(KeptAccount(id: newId(), name: name, parentId: parent.id, type: type, billRounding: "none", contactId: id))
        }
    }

    /// What is nil was not changed; an empty detail is cleared.
    private mutating func change(_ before: KeptContact, _ change: ContactChange) throws {
        var contact = before
        if let typed = change.name {
            let name = try Keeping.clean(typed, most: Dealings.mostName)
            if name != before.name {
                try check(name: name, but: before.id)
                for i in rows.accounts.indices where rows.accounts[i].contactId == before.id { rows.accounts[i].name = name }
                contact.name = name
            }
        }
        if let email = change.email { contact.email = detail(email) }
        if let phone = change.phone { contact.phone = detail(phone) }
        if let notes = change.notes { contact.notes = detail(notes) }
        put(contact)
    }

    private mutating func archive(_ contact: KeptContact) throws {
        if contact.archivedAt != nil { return }
        for type in AccountTypes.all {
            let id = accounts(of: contact.id).first { $0.type == type }?.id
            let held = rows.lines.filter { $0.accountId == id }.map { $0.side == "debit" ? amountValue($0.amount) : -amountValue($0.amount) }.total()
            if held == 0 { continue }
            let owed = AccountTypes.owed(type)
            let currency = rows.profile.currency
            throw Refused((owed ? "You still owe \(contact.name) " : "\(contact.name) still owes you ")
                + withCurrency(formatMoney(amountText(abs(held)), grouping(for: currency)), currency)
                + (AccountTypes.budget.contains(type) ? "" : " outside the budget") + ": settle up first!")
        }
        var gone = contact
        gone.archivedAt = moment()
        put(gone)
    }

    /// Someone money never moved with goes for good; anyone else is archived.
    private mutating func remove(_ contact: KeptContact) throws {
        let accounts = Set(accounts(of: contact.id).map(\.id))
        if rows.dealings.contains(where: { $0.contactId == contact.id }) || rows.shares.contains(where: { $0.contactId == contact.id })
            || rows.lines.contains(where: { accounts.contains($0.accountId) }) { return try archive(contact) }
        rows.contacts.removeAll { $0.id == contact.id }
        rows.accounts.removeAll { accounts.contains($0.id) }
    }

    // MARK: What is owed

    private typealias Owed = (row: KeptObligation, amount: Decimal)

    private func settled(_ obligation: KeptObligation) -> Decimal {
        rows.settlements.filter { $0.obligationId == obligation.id }.map { amountValue($0.amount) }.total()
    }

    private func owed(from entryId: String) -> [KeptObligation] { rows.obligations.filter { $0.sourceTransactionId == entryId } }

    /// What is still owed one way on one side of the budget's edge, the oldest first, with how much of it.
    private func open(_ contactId: String, _ direction: String, outside: Bool) -> [Owed] {
        let found = rows.obligations.filter { $0.contactId == contactId && $0.direction == direction && $0.outside == outside }
            .map { Owed(row: $0, amount: amountValue($0.originalAmount) - settled($0)) }.filter { $0.amount > 0 }
        if found.count < 2 { return found }
        let dates = Dictionary(rows.entries.map { ($0.id, $0.date) }) { _, last in last }
        func place(_ row: KeptObligation) -> String { (dates[row.sourceTransactionId] ?? "") + row.created + row.id }
        return found.sorted { inOrder(place($0.row), place($1.row)) }
    }

    /// The oldest first, until `amount` is used up.
    private func take(_ amount: Decimal, of owed: [Owed]) -> [Owed] {
        var left = amount
        return owed.compactMap { one in
            let part = min(one.amount, left)
            left -= part
            return part > 0 ? (one.row, part) : nil
        }
    }

    private mutating func dealt(_ contactId: String, _ entryId: String, _ purpose: String, _ direction: String) throws {
        if rows.dealings.contains(where: { $0.contactId == contactId && $0.transactionId == entryId }) { throw Dealings.saved }
        rows.dealings.append(KeptDealing(id: newId(), contactId: contactId, transactionId: entryId, purpose: purpose, direction: direction, created: moment()))
    }

    private mutating func owe(_ contactId: String, _ entryId: String, _ source: String, _ direction: String, _ amount: Decimal, outside: Bool = false) {
        rows.obligations.append(KeptObligation(id: newId(), contactId: contactId, sourceTransactionId: entryId, sourceType: source, direction: direction,
                                               outside: outside, originalAmount: amountText(amount), created: moment()))
    }

    private mutating func clear(_ entryId: String, _ parts: [Owed]) {
        rows.settlements += parts.map { KeptSettlement(id: newId(), obligationId: $0.row.id, settlementTransactionId: entryId, amount: amountText($0.amount)) }
    }

    /// Whoever is owed both ways now: the smaller side is cleared in full and as much of the larger, the oldest first, by
    /// one entry between their two accounts.
    private mutating func evenOut(_ contactIds: [String]) throws {
        for contact in try grouped(contactIds, by: { $0 }).map({ try contact($0.key) }) {
            for outside in [false, true] {
                let owes = open(contact.id, Dealings.receivable, outside: outside), owed = open(contact.id, Dealings.payable, outside: outside)
                let amount = min(owes.map(\.amount).total(), owed.map(\.amount).total())
                if amount <= 0 { continue }
                let cleared = take(amount, of: owes) + take(amount, of: owed)
                let from = Set(cleared.map(\.row.sourceTransactionId))
                let date = rows.entries.filter { from.contains($0.id) }.map(\.date).max() ?? today
                let entry = blank(newId(), date, payee: contact.name, comment: "Evened out")
                try write(entry, [
                    line(try account(contact, receivable: false, outside: outside), "debit", amount),
                    line(try account(contact, receivable: true, outside: outside), "credit", amount),
                ])
                try dealt(contact.id, entry.id, "netoff", "received")
                clear(entry.id, cleared)
            }
        }
    }

    /// Before something is undone: what evened it out goes, so what that cleared is owed again.
    private mutating func release(_ obligations: [KeptObligation]) {
        let ids = Set(obligations.map(\.id))
        let evened = Set(rows.dealings.filter { $0.purpose == "netoff" }.map(\.transactionId))
        for entryId in Set(rows.settlements.filter { ids.contains($0.obligationId) && evened.contains($0.settlementTransactionId) }.map(\.settlementTransactionId)) {
            erase(entryId)
        }
    }

    /// Everything kept about an entry done with contacts.
    private mutating func purge(_ entryId: String) {
        let owed = Set(owed(from: entryId).map(\.id))
        let splits = Set(rows.splits.filter { $0.transactionId == entryId }.map(\.id))
        rows.settlements.removeAll { $0.settlementTransactionId == entryId || owed.contains($0.obligationId) }
        rows.obligations.removeAll { owed.contains($0.id) }
        rows.dealings.removeAll { $0.transactionId == entryId }
        rows.splits.removeAll { splits.contains($0.id) }
        rows.shares.removeAll { splits.contains($0.splitId) }
    }

    private mutating func erase(_ entryId: String) {
        purge(entryId)
        rows = writing().erased(entryId)
    }

    /// What an entry left owed, nothing of it paid back; `refusal` says so when some was.
    @discardableResult
    private mutating func unpaid(_ entryId: String, or refusal: Refused) throws -> [KeptObligation] {
        let owed = owed(from: entryId)
        release(owed)
        if owed.contains(where: { settled($0) != 0 }) { throw refusal }
        return owed
    }

    // MARK: An entry with contacts on it

    /// What contacts made of an entry; a gift only names someone, so that entry is an ordinary one.
    private func made(of entryId: String) -> [KeptDealing] { rows.dealings.filter { $0.transactionId == entryId && $0.purpose != "gift" } }

    func concerns(_ form: EntryForm) -> Bool { form.share != nil || form.payeeContact != nil || !named(form).isEmpty }
    func concerns(_ entryId: String) -> Bool { rows.dealings.contains { $0.transactionId == entryId } }

    private func named(_ form: EntryForm) -> Set<String> {
        let contacts = Set(rows.contacts.map(\.id))
        return Set(form.rows.compactMap(\.choice).filter(contacts.contains))
    }

    mutating func record(_ id: String, _ form: EntryForm) throws -> Rows {
        let fresh = blank(id, form.date)
        if let share = form.share {
            try self.share(fresh, form, share, onto: false)
        } else if !named(form).isEmpty {
            if !form.tags.isEmpty || form.relatedId != nil { throw Refused("tags and related entries are not available for money moved to or from a contact!") }
            let (contact, money) = try transfer(form)
            try move(id, contact, money, form.envelopes)
        } else {
            let way = try gift(form)
            rows = try writing().ordinary(fresh, form)
            if let contact = form.payeeContact { try dealt(try active(contact).id, id, "gift", way) }
        }
        return rows
    }

    mutating func change(_ entry: KeptEntry, _ form: EntryForm) throws -> Rows {
        let purposes = Set(made(of: entry.id).map(\.purpose))
        if let share = form.share {
            try release(entry.id, purposes)
            try self.share(entry, form, share, onto: true)
        } else if !named(form).isEmpty {
            if !purposes.isSubset(of: Dealings.lent) { try release(entry.id, purposes) }
            let (contact, money) = try transfer(form)
            try lend(entry, contact, money, form)
        } else {
            try release(entry.id, purposes)
            let way = try gift(form)
            rows.dealings.removeAll { $0.transactionId == entry.id && $0.purpose == "gift" }
            if let contact = form.payeeContact { try dealt(try active(contact).id, entry.id, "gift", way) }
            rows = try writing().ordinary(entry, form)
        }
        return rows
    }

    /// What was done with contacts is undone, each kind its own way.
    mutating func delete(_ entryId: String) throws -> Rows {
        switch made(of: entryId).first?.purpose {
        case nil: rows = writing().erased(entryId)
        case "netoff": throw Refused("an evened-out entry goes by itself when one of the two is undone!")
        case "settlement", "forgiven": try undo(entryId, or: Refused("something was settled against what this left over: reverse that first!"))
        case "income": try undo(entryId, or: Dealings.paidBack)
        default: try undo(entryId, or: Refused("something was settled against this: reverse the settlement first!"))
        }
        return rows
    }

    private mutating func undo(_ entryId: String, or refusal: Refused) throws {
        let contacts = made(of: entryId).map(\.contactId)
        try unpaid(entryId, or: refusal)
        erase(entryId)
        try evenOut(contacts)
    }

    /// Before an entry is saved as something else, what it was goes.
    private mutating func release(_ entryId: String, _ purposes: Set<String>) throws {
        if purposes.isEmpty { return }
        if purposes != ["expense"], purposes != ["income"], !purposes.isSubset(of: Dealings.lent) {
            throw Refused("only a loan, a borrowing, or a bill or income shared with contacts can be changed here: use the contact's page!")
        }
        let contacts = made(of: entryId).map(\.contactId)
        try unpaid(entryId, or: Dealings.paidBack)
        purge(entryId)
        try evenOut(contacts)
    }

    /// Which way a gift goes; refused where nobody can be named.
    private func gift(_ form: EntryForm) throws -> String {
        if form.payeeContact != nil, form.kind != "expense", form.kind != "income" {
            throw Refused("a contact can be named on an expense or an income only: use a transfer to lend or borrow!")
        }
        return form.kind == "income" ? "received" : "sent"
    }

    private func noEnvelopes(_ form: EntryForm, _ what: String) throws {
        if form.envelopes?.isEmpty == false { throw Refused("envelopes are not chosen here for \(what): set them on the entry's page!") }
    }

    private func number(_ text: String?) -> Decimal? { text.flatMap { Changing.value($0) } }

    private func amount(_ text: String) throws -> Decimal {
        guard let amount = number(text), amount > 0 else { throw Refused("amount must be positive!") }
        return amount
    }

    private func line(_ account: String, _ side: String, _ amount: Decimal, postedOn: String? = nil) -> EntryRow {
        EntryRow(choice: account, side: side, amount: amountText(amount), postedOn: postedOn)
    }

    private mutating func blank(_ id: String, _ date: String, payee: String? = nil, comment: String? = nil) -> KeptEntry {
        KeptEntry(id: id, date: date, payee: payee, comment: comment, relatedId: nil, createdVia: nil, updatedVia: nil, source: nil, created: moment())
    }

    /// One of the person's own accounts, where money is kept or paid from.
    private func own(_ id: String) throws -> String {
        guard let account = rows.accounts.first(where: { $0.id == id }) else { throw Refused("account '\(id)' not found!") }
        if account.contactId != nil { throw Refused("'\(account.name)' belongs to a contact: name one of your own accounts!") }
        if account.type == nil { throw Refused("'\(account.name)' is not an asset or liability account of yours!") }
        return id
    }

    private mutating func write(_ entry: KeptEntry, _ lines: [EntryRow], tags: [String] = [], envelopes: [EnvelopePartBody]? = nil) throws {
        rows = try writing().ordinary(entry, EntryForm(kind: "other", date: entry.date, payee: entry.payee, comment: entry.comment, rows: lines, tags: tags,
                                                       relatedId: entry.relatedId, envelopes: envelopes))
    }

    // MARK: Money lent, borrowed and paid back

    /// Money that goes to someone (`sent`) or comes from them, by one of the person's own accounts.
    private struct Money {
        let sent: Bool
        let amount: Decimal
        let date: String
        let accountId: String
        let description: String?
        let outside: Bool
        var direction: String { sent ? "sent" : "received" }
        var purpose: String { sent ? "loan" : "borrowing" }
        /// What new money this way leaves owed.
        var leaves: String { sent ? Dealings.receivable : Dealings.payable }
        /// What it pays back when that is owed.
        var clears: String { sent ? Dealings.payable : Dealings.receivable }
    }

    /// The loan or borrowing a form describes: a person on one side, one of the person's accounts on the other.
    private func transfer(_ form: EntryForm) throws -> (KeptContact, Money) {
        // Kept outside, it leaves the budget or comes into it: envelopes pay for it or get it back.
        if !form.outside { try noEnvelopes(form, Dealings.withAContact) }
        let contacts = named(form)
        let theirs = form.rows.filter { $0.choice.map(contacts.contains) == true }, mine = form.rows.filter { $0.choice.map(contacts.contains) != true }
        guard theirs.count == 1, mine.count == 1, let contact = theirs[0].choice, let account = mine[0].choice, theirs[0].side != mine[0].side else {
            throw Refused("a contact goes on one side, one of your accounts on the other, for one amount!")
        }
        let amount = try amount(theirs[0].amount)
        if try self.amount(mine[0].amount) != amount { throw Refused("the amount to or from a contact must be the same on both sides!") }
        return (try active(contact), Money(sent: theirs[0].side == "debit", amount: amount, date: form.date, accountId: try own(account),
                                          description: detail(form.comment), outside: form.outside))
    }

    /// Money from someone who owes pays that back first, and to someone who is owed likewise; only the rest is new.
    private mutating func move(_ id: String, _ contact: KeptContact, _ money: Money, _ envelopes: [EnvelopePartBody]?) throws {
        let owed = open(contact.id, money.clears, outside: money.outside).map(\.amount).total()
        if owed > 0 { return try settle(id, contact, money, excess: money.amount > owed ? money.purpose : nil, envelopes) }
        try write(blank(id, money.date, payee: contact.name, comment: money.description), try lines(contact, money), envelopes: envelopes)
        try dealt(contact.id, id, money.purpose, money.direction)
        owe(contact.id, id, money.purpose, money.leaves, money.amount, outside: money.outside)
        try evenOut([contact.id])
    }

    private func lines(_ contact: KeptContact, _ money: Money) throws -> [EntryRow] {
        let mine = line(money.accountId, money.sent ? "credit" : "debit", money.amount)
        let theirs = line(try account(contact, receivable: money.sent, outside: money.outside), money.sent ? "debit" : "credit", money.amount)
        return money.sent ? [theirs, mine] : [mine, theirs]
    }

    /// An entry that was there becomes a loan or a borrowing, or another one; it keeps what else it says.
    private mutating func lend(_ entry: KeptEntry, _ contact: KeptContact, _ money: Money, _ form: EntryForm) throws {
        let made = rows.dealings.filter { $0.transactionId == entry.id }
        if let first = made.first, !Dealings.lent.contains(first.purpose) {
            throw Refused("only a loan or a borrowing can be changed here: change the rest on the contact's page!")
        }
        try unpaid(entry.id, or: Dealings.paidBack)
        var changed = entry
        changed.date = money.date
        changed.payee = contact.name
        changed.comment = money.description
        changed.relatedId = form.relatedId
        try write(changed, try lines(contact, money), tags: form.tags, envelopes: form.envelopes)
        if made.isEmpty {
            try dealt(contact.id, entry.id, money.purpose, money.direction)
            owe(contact.id, entry.id, money.purpose, money.leaves, money.amount, outside: money.outside)
        } else {
            for i in rows.dealings.indices where rows.dealings[i].transactionId == entry.id {
                rows.dealings[i].contactId = contact.id
                rows.dealings[i].purpose = money.purpose
                rows.dealings[i].direction = money.direction
            }
            for i in rows.obligations.indices where rows.obligations[i].sourceTransactionId == entry.id {
                rows.obligations[i].contactId = contact.id
                rows.obligations[i].sourceType = money.purpose
                rows.obligations[i].direction = money.leaves
                rows.obligations[i].outside = money.outside
                rows.obligations[i].originalAmount = amountText(money.amount)
            }
        }
        try evenOut([contact.id])
    }

    /// Clears what is owed, the oldest first. `excess`: what more than that is (a new loan or borrowing).
    private mutating func settle(_ id: String, _ contact: KeptContact, _ money: Money, excess: String?, _ envelopes: [EnvelopePartBody]? = nil) throws {
        let cleared = take(money.amount, of: open(contact.id, money.clears, outside: money.outside))
        let held = cleared.map(\.amount).total()
        let rest = money.amount - held
        if rest > 0, excess == nil {
            let uses = money.sent ? "loan, advance, gift" : "borrowing, advance, gift"
            throw Refused("\(amountText(rest)) more than is owed: say what the rest is (excess_as: \(uses)) or settle less!")
        }
        var lines = [line(money.accountId, money.sent ? "credit" : "debit", money.amount)]
        let theirs = money.sent ? "debit" : "credit"
        if held > 0 { lines.append(line(try account(contact, receivable: !money.sent, outside: money.outside), theirs, held)) }
        if rest > 0 { lines.append(line(try account(contact, receivable: money.sent, outside: money.outside), theirs, rest)) }
        try write(blank(id, money.date, payee: contact.name, comment: money.description), lines, envelopes: envelopes)
        try dealt(contact.id, id, "settlement", money.direction)
        clear(id, cleared)
        if rest > 0, let excess { owe(contact.id, id, excess, money.leaves, rest, outside: money.outside) }
        try evenOut([contact.id])
    }

    /// Lets go of what is owed, or is let off it: spending or income, though no money moves.
    private mutating func forgive(_ id: String, _ contact: KeptContact, _ form: Forgive) throws {
        let receivable = form.direction == Dealings.receivable
        let outside = form.outside
        let amount = try amount(form.amount)
        let cleared = take(amount, of: open(contact.id, form.direction, outside: outside))
        let held = cleared.map(\.amount).total()
        if held < amount {
            let whom = receivable ? "to you" : "by you"
            throw Refused(held > 0 ? "only \(amountText(held)) is owed \(whom): forgive at most that!" : "nothing is owed \(whom): there is nothing to forgive!")
        }
        let root = try root(receivable ? "Expenses" : "Income")
        var target = root
        if let chosen = form.categoryId {
            guard let category = rows.accounts.first(where: { $0.id == chosen }) else { throw Refused("category not found!") }
            if category.parentId != root.id {
                throw Refused("'\(category.name)' is an \(receivable ? "income" : "expense") category: it cannot go on a line to \(root.name)!")
            }
            target = category
        }
        let into = line(target.id, receivable ? "debit" : "credit", amount)
        let theirs = line(try account(contact, receivable: receivable, outside: outside), receivable ? "credit" : "debit", amount)
        try write(blank(id, form.date, payee: contact.name, comment: detail(form.description)), receivable ? [into, theirs] : [theirs, into])
        try dealt(contact.id, id, "forgiven", receivable ? "sent" : "received")
        clear(id, cleared)
        try evenOut([contact.id])
    }

    // MARK: What was owed before finode

    private mutating func openingLines(_ contact: KeptContact, receivable: Bool, outside: Bool, _ amount: Decimal, _ openingId: String) throws -> [EntryRow] {
        let equity = try root("Equity").id
        let opening: String
        if let there = rows.accounts.first(where: { $0.parentId == equity && $0.name == openingBalancesName }) {
            opening = there.id
        } else {
            rows.accounts.append(KeptAccount(id: openingId, name: openingBalancesName, parentId: equity, billRounding: "none"))
            opening = openingId
        }
        let theirs = try account(contact, receivable: receivable, outside: outside)
        return [line(receivable ? theirs : opening, "debit", amount), line(receivable ? opening : theirs, "credit", amount)]
    }

    private mutating func open(_ id: String, _ contact: KeptContact, _ form: OpeningBalance, _ openingId: String) throws {
        let receivable = form.direction == Dealings.receivable
        let amount = try amount(form.amount)
        let lines = try openingLines(contact, receivable: receivable, outside: form.outside, amount, openingId)
        try write(blank(id, form.date, payee: "Opening balance", comment: detail(form.description)), lines)
        try dealt(contact.id, id, "opening", receivable ? "sent" : "received")
        owe(contact.id, id, "opening", form.direction, amount, outside: form.outside)
        try evenOut([contact.id])
    }

    private mutating func change(opening id: String, _ change: OpeningChange) throws {
        guard let dealing = rows.dealings.first(where: { $0.transactionId == id && $0.purpose == "opening" }),
              var entry = rows.entries.first(where: { $0.id == id }), let obligation = owed(from: id).first else { throw Refused("transfer not found!") }
        let contact = try active(dealing.contactId)
        release([obligation])
        let paid = settled(obligation)
        let direction = change.direction ?? obligation.direction
        let amount = try change.amount.map { try self.amount($0) } ?? amountValue(obligation.originalAmount)
        if paid > 0, direction != obligation.direction { throw Refused("part of this has been paid back: who owes whom can't change!") }
        if amount < paid { throw Refused("\(amountText(paid)) of this has been paid back: the amount can't go below that!") }
        let receivable = direction == Dealings.receivable
        entry.date = change.date ?? entry.date
        if let description = change.description { entry.comment = detail(description) }
        try write(entry, try openingLines(contact, receivable: receivable, outside: obligation.outside, amount, newId()))
        for i in rows.obligations.indices where rows.obligations[i].id == obligation.id {
            rows.obligations[i].direction = direction
            rows.obligations[i].originalAmount = amountText(amount)
        }
        for i in rows.dealings.indices where rows.dealings[i].id == dealing.id { rows.dealings[i].direction = receivable ? "sent" : "received" }
        try evenOut([contact.id])
    }

    // MARK: Shared bills and income

    private var places: Int { Currencies.places(rows.profile.currency) }

    private func tooFine(_ amount: Decimal) -> Bool { Currencies.tooFine(amount, rows.profile.currency) }
    private var tooManyPlaces: Refused { Refused("amounts can have at most \(places) decimal places!") }

    private mutating func share(_ entry: KeptEntry, _ form: EntryForm, _ share: Share, onto: Bool) throws {
        guard let typed = form.total else { throw Refused("amount is required!") }
        let total = try amount(typed)
        if share.kind == "income" { try income(entry, form, share, total) } else { try bill(entry, form, share, total, onto: onto) }
    }

    private func check(contacts share: Share) throws {
        let known = Set(rows.contacts.map(\.id))
        if share.contacts.contains(where: { !known.contains($0.contactId) }) { throw Refused("contact not found!") }
    }

    private func titled(_ entry: KeptEntry, _ form: EntryForm, or otherwise: String) -> KeptEntry {
        var titled = entry
        titled.date = form.date
        titled.payee = detail(form.payee) ?? otherwise
        titled.comment = detail(form.comment)
        titled.relatedId = form.relatedId
        return titled
    }

    /// One of the person's own categories of a kind, open.
    private func check(category id: String, under root: KeptAccount, _ kind: String) throws {
        guard let category = rows.accounts.first(where: { $0.id == id && $0.parentId == root.id }) else {
            throw Refused("the category must be one of your \(kind) categories!")
        }
        if category.closedOn != nil { throw Refused("category '\(category.name)' is closed: reopen it to use it!") }
    }

    /// A bill the person paid: their own share is spent, each of the others owes theirs.
    private mutating func bill(_ entry: KeptEntry, _ form: EntryForm, _ share: Share, _ total: Decimal, onto: Bool) throws {
        let split = try split(share, total)
        let paid = form.rows.filter { $0.side == "credit" }
        if paid.isEmpty || paid.contains(where: { $0.choice == nil }) { throw Refused("choose the account you paid from!") }
        let spent = form.rows.filter { $0.side == "debit" && amountValue($0.amount) > 0 }
        let expenses = try root("Expenses")
        for id in spent.compactMap(\.choice) { try check(category: id, under: expenses, "expense") }
        let out = try paid.map { line(try own($0.choice!), "credit", try amount($0.amount), postedOn: $0.postedOn) }
        if Set(out.map(\.choice)).count != out.count { throw Refused("an account is listed twice among your payments!") }
        let left = paid.map { amountValue($0.amount) }.total()
        if left != total { throw Refused("the accounts add up to \(Changing.plain(left)), not the bill's \(Changing.plain(total)): say what each one paid!") }
        let categories = Set(rows.accounts.filter { $0.id == expenses.id || $0.parentId == expenses.id }.map(\.id))
        let before = rows.lines.filter { $0.transactionId == entry.id && $0.side == "debit" && categories.contains($0.accountId) }
        var parts = spent.map { ($0.choice ?? expenses.id, amountValue($0.amount)) }
        if parts.isEmpty, onto { parts = before.map { ($0.accountId, amountValue($0.amount)) } }
        if parts.isEmpty { parts = [(expenses.id, 1)] }
        let mine = split[0].amount
        let spending = mine == 0 ? [] : zip(parts, shared(mine, parts.map(\.1), places: places)).filter { $0.1 > 0 }.map { line($0.0.0, "debit", $0.1) }
        let others = split.dropFirst().map { (id: $0.contactId!, amount: $0.amount) }
        let owing = try others.filter { $0.amount > 0 }.map { line(try account(try contact($0.id), receivable: true, outside: false), "debit", $0.amount) }
        let lines = spending + out + owing
        let envelopes = form.envelopes ?? (onto ? writing().shrunk(entry.id, lines) : nil)
        try write(titled(entry, form, or: "Shared bill"), lines, tags: form.tags, envelopes: envelopes)
        let payee = rows.entries.first { $0.id == entry.id }?.payee ?? ""
        let made = KeptSplit(id: newId(), transactionId: entry.id, description: payee, date: form.date, totalAmount: amountText(total),
                             splitMethod: share.method ?? "equal")
        rows.splits.append(made)
        for (i, one) in split.enumerated() {
            rows.shares.append(KeptShare(id: newId(), splitId: made.id, contactId: one.contactId, isSelf: one.contactId == nil,
                                         shareAmount: amountText(one.amount), shareValue: one.value.map(amountText), created: moment(i)))
        }
        for one in others {
            try dealt(one.id, entry.id, "expense", "sent")
            if one.amount > 0 { owe(one.id, entry.id, "shared_expense", Dealings.receivable, one.amount) }
        }
        try evenOut(others.map(\.id))
    }

    /// One person's share of a bill; the owner's comes first and names no one.
    struct Part {
        let contactId: String?
        let amount: Decimal
        let value: Decimal?
    }

    /// Who bears how much of a bill.
    func split(_ share: Share, _ total: Decimal) throws -> [Part] {
        try check(contacts: share)
        if share.contacts.isEmpty { throw Refused("choose who shares it!") }
        if tooFine(total) { throw tooManyPlaces }
        let ids = share.contacts.map(\.contactId)
        if Set(ids).count != ids.count { throw Refused("a contact is listed twice!") }
        for id in ids { _ = try active(id) }
        let method = share.method ?? "equal"
        let typed = [number(share.selfValue)] + share.contacts.map { number($0.value) }
        let amounts = method == "equal" ? shared(total, typed.map { _ in 1 }, places: places) : try byValues(method, typed, total)
        return zip([nil] + ids.map(Optional.some), zip(amounts, typed)).map { Part(contactId: $0, amount: $1.0, value: method == "equal" ? nil : $1.1) }
    }

    private func byValues(_ method: String, _ typed: [Decimal?], _ total: Decimal) throws -> [Decimal] {
        let values = typed.compactMap { $0 }
        if values.count != typed.count { throw Refused("every participant needs a value for a split by \(method)!") }
        if values.contains(where: { $0 < 0 }) { throw Refused("a share cannot be negative!") }
        let sum = values.total()
        switch method {
        case "shares":
            if sum == 0 { throw Refused("at least one participant needs a share above zero!") }
            return shared(total, values, places: places)
        case "percentage":
            if sum != 100 { throw Refused("the percentages add up to \(Changing.plain(sum)), not 100!") }
            return shared(total, values, places: places)
        default:
            if values.contains(where: tooFine) { throw tooManyPlaces }
            if sum != total { throw Refused("the amounts add up to \(Changing.plain(sum)), not the total \(Changing.plain(total))!") }
            return values
        }
    }

    /// Income shared with contacts: what is theirs is held for them, what they received is owed by them.
    private mutating func income(_ entry: KeptEntry, _ form: EntryForm, _ share: Share, _ total: Decimal) throws {
        try noEnvelopes(form, "income shared with contacts")
        let parts = try incomeParts(share, total)
        var lines: [EntryRow] = []
        if parts.mine > 0 { lines.append(line(try share.categoryId ?? root("Income").id, "credit", parts.mine)) }
        for one in parts.theirs { lines.append(line(try account(try contact(one.id), receivable: false, outside: false), "credit", one.amount)) }
        if parts.landed > 0, let into = share.accountId { lines.append(line(into, "debit", parts.landed)) }
        for one in parts.received { lines.append(line(try account(try contact(one.id), receivable: true, outside: false), "debit", one.amount)) }
        try write(titled(entry, form, or: "Shared income"), lines, tags: form.tags)
        for one in parts.theirs {
            try dealt(one.id, entry.id, "income", "received")
            owe(one.id, entry.id, "shared_income", Dealings.payable, one.amount)
        }
        for one in parts.received {
            try dealt(one.id, entry.id, "income", "sent")
            owe(one.id, entry.id, "shared_income", Dealings.receivable, one.amount)
        }
        try evenOut((parts.theirs + parts.received).map(\.id))
    }

    typealias Held = (id: String, amount: Decimal)

    /// Whose an income is: the owner's part, what belongs to others, what others received of it, and what landed.
    struct IncomeParts {
        let mine: Decimal
        let theirs: [Held]
        let received: [Held]
        let landed: Decimal
    }

    func incomeParts(_ share: Share, _ total: Decimal) throws -> IncomeParts {
        try check(contacts: share)
        func typed(_ value: (ShareContact) -> String?) -> [Held] {
            share.contacts.compactMap { one in number(value(one)).flatMap { $0 > 0 ? (one.contactId, $0) : nil } }
        }
        let theirs = typed(\.theirs), received = typed(\.received)
        let landed = total - received.map(\.amount).total()
        if landed > 0, share.accountId == nil { throw Refused("choose the account it was paid into!") }
        if ([total] + (theirs + received).map(\.amount)).contains(where: tooFine) { throw tooManyPlaces }
        if let category = share.categoryId { try check(category: category, under: try root("Income"), "income") }
        if theirs.isEmpty, received.isEmpty { throw Refused("name a contact: a part that is theirs, or money they received for you!") }
        let held = Set(theirs.map(\.id)), got = Set(received.map(\.id))
        if held.count != theirs.count || got.count != received.count { throw Refused("a contact is listed twice!") }
        if !held.isDisjoint(with: got) { throw Refused("a contact can't have both a part of this and have received it for you!") }
        for one in theirs + received { _ = try active(one.id) }
        if landed > 0, let into = share.accountId { _ = try own(into) }
        let mine = total - theirs.map(\.amount).total()
        if mine < 0 { throw Refused("their parts add up to more than the total!") }
        if landed < 0 {
            throw Refused("the money received adds up to \(Changing.plain(total - landed)), not the total \(Changing.plain(total)): say where the rest went!")
        }
        return IncomeParts(mine: mine, theirs: theirs, received: received, landed: landed)
    }
}

/// How many decimals a currency has (backend/finode/currencies.py).
enum Currencies {
    private static let none: Set<String> = ["BIF", "CLP", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW", "PYG", "RWF", "UGX", "VND", "VUV", "XAF", "XOF", "XPF"]
    private static let three: Set<String> = ["BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"]
    static func places(_ currency: String?) -> Int {
        guard let currency else { return 2 }
        return none.contains(currency) ? 0 : three.contains(currency) ? 3 : 2
    }
    /// Whether an amount has more decimals than its currency.
    static func tooFine(_ amount: Decimal, _ currency: String?) -> Bool { rounded(amount, places(currency), .down) != amount }
}

private func rounded(_ value: Decimal, _ places: Int, _ mode: NSDecimalNumber.RoundingMode) -> Decimal {
    var value = value, result = Decimal()
    NSDecimalRound(&result, &value, places, mode)
    return result
}

/// `total` in proportion to `weights`, adding up to it exactly: what is left over goes a unit at a time to the largest
/// fractions, the earlier first (services/ledger/splits.py).
func shared(_ total: Decimal, _ weights: [Decimal], places: Int) -> [Decimal] {
    let sum = weights.total()
    let unit = Decimal(sign: .plus, exponent: -places, significand: 1)
    // The division is not exact: a hair under a whole unit is that unit.
    let whole = weights.map { weight -> Decimal in
        let down = rounded(total * weight / sum, places, .down)
        return (down + unit) * sum <= total * weight ? down + unit : down
    }
    let spare = NSDecimalNumber(decimal: (total - whole.total()) / unit).intValue
    let rest = weights.indices.map { total * weights[$0] - whole[$0] * sum }
    let first = Set(weights.indices.sorted { rest[$0] != rest[$1] ? rest[$0] > rest[$1] : $0 < $1 }.prefix(spare))
    return whole.indices.map { first.contains($0) ? whole[$0] + unit : whole[$0] }
}
