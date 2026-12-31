import Foundation

/// Something the person did to their books on this phone, as `POST /api/sync` takes it (docs/developer/reference/sync.md):
/// what they did, not the rows it made. The phone names what is new, so it can be changed again before the server has it.
/// `basedOn` is the revision of the books the person was looking at.
enum Action: Equatable {
    case record(id: String, form: EntryForm)
    case change(id: String, basedOn: Int, form: EntryForm)
    case delete(id: String, basedOn: Int)
    case categories(id: String, basedOn: Int, parts: [CategoryPartBody])
    case envelopes(id: String, basedOn: Int, parts: [EnvelopePartBody])
    case move(id: String, move: MoveForm)
    case books(BooksAction)
    case contacts(ContactsAction)

    /// What this is about: an entry, a move between envelopes, an account, a category, an envelope, a tag or a contact.
    var id: String {
        switch self {
        case .record(let id, _), .change(let id, _, _), .delete(let id, _), .categories(let id, _, _), .envelopes(let id, _, _), .move(let id, _): return id
        case .books(let action): return action.id
        case .contacts(let action): return action.id
        }
    }

    /// Whether it adds what it is about: until the server has it, nothing there goes by that id.
    var adds: Bool {
        switch self {
        case .record, .move: return true
        case .books(let action): return action.adds
        case .contacts(let action): return action.adds
        default: return false
        }
    }

    /// What else it names: accounts, categories, envelopes, contacts, another entry.
    var names: [String] {
        switch self {
        case .record(_, let form), .change(_, _, let form):
            return form.names
        case .delete: return []
        case .categories(_, _, let parts): return parts.map(\.categoryId)
        case .envelopes(_, _, let parts): return parts.map(\.envelopeId)
        case .move(_, let move): return [move.fromEnvelopeId, move.toEnvelopeId].compactMap { $0 }
        case .books(.mergeEnvelope(_, let into)): return [into]
        case .books: return []
        case .contacts(let action): return action.names
        }
    }

    /// Nil for what is new, which nobody else can have changed, and for what never clashes.
    var basedOn: Int? {
        switch self {
        case .contacts(let action): return action.basedOn
        case .record, .move, .books: return nil
        case .change(_, let revision, _), .delete(_, let revision), .categories(_, let revision, _), .envelopes(_, let revision, _): return revision
        }
    }

    func based(on revision: Int) -> Action {
        switch self {
        case .contacts(.changeOpening(let id, _, let change)): return .contacts(.changeOpening(id: id, basedOn: revision, change: change))
        case .record, .move, .books, .contacts: return self
        case .change(let id, _, let form): return .change(id: id, basedOn: revision, form: form)
        case .delete(let id, _): return .delete(id: id, basedOn: revision)
        case .categories(let id, _, let parts): return .categories(id: id, basedOn: revision, parts: parts)
        case .envelopes(let id, _, let parts): return .envelopes(id: id, basedOn: revision, parts: parts)
        }
    }
}

/// Money into an envelope (from none: Unallocated), between two, or back (to none).
struct MoveForm: Codable, Equatable {
    var date: String
    var fromEnvelopeId: String?
    var toEnvelopeId: String?
    var amount: String
    var note: String?
    var allowShort: Bool? = nil
}

extension Action: Codable {
    private enum Keys: String, CodingKey { case what = "do", id, basedOn, form, parts, move }
    private static let onEntries: Set<String> = ["record", "change", "delete", "categories", "envelopes", "move"]

    init(from decoder: Decoder) throws {
        let box = try decoder.container(keyedBy: Keys.self)
        let what = try box.decode(String.self, forKey: .what)
        guard Action.onEntries.contains(what) else {
            self = ContactsAction.known.contains(what) ? .contacts(try ContactsAction(from: decoder)) : .books(try BooksAction(from: decoder))
            return
        }
        let id = try box.decode(String.self, forKey: .id)
        let revision = try box.decodeIfPresent(Int.self, forKey: .basedOn) ?? 0
        switch what {
        case "record": self = .record(id: id, form: try box.decode(EntryForm.self, forKey: .form))
        case "change": self = .change(id: id, basedOn: revision, form: try box.decode(EntryForm.self, forKey: .form))
        case "delete": self = .delete(id: id, basedOn: revision)
        case "categories": self = .categories(id: id, basedOn: revision, parts: try box.decode([CategoryPartBody].self, forKey: .parts))
        case "envelopes": self = .envelopes(id: id, basedOn: revision, parts: try box.decode([EnvelopePartBody].self, forKey: .parts))
        case "move": self = .move(id: id, move: try box.decode(MoveForm.self, forKey: .move))
        default: throw DecodingError.dataCorruptedError(forKey: .what, in: box, debugDescription: "'\(what)' is not an action")
        }
    }

    func encode(to encoder: Encoder) throws {
        if case .books(let action) = self { return try action.encode(to: encoder) }
        if case .contacts(let action) = self { return try action.encode(to: encoder) }
        var box = encoder.container(keyedBy: Keys.self)
        try box.encode(id, forKey: .id)
        try box.encodeIfPresent(basedOn, forKey: .basedOn)
        switch self {
        case .record(_, let form):
            try box.encode("record", forKey: .what)
            try box.encode(form, forKey: .form)
        case .change(_, _, let form):
            try box.encode("change", forKey: .what)
            try box.encode(form, forKey: .form)
        case .delete: try box.encode("delete", forKey: .what)
        case .categories(_, _, let parts):
            try box.encode("categories", forKey: .what)
            try box.encode(parts, forKey: .parts)
        case .envelopes(_, _, let parts):
            try box.encode("envelopes", forKey: .what)
            try box.encode(parts, forKey: .parts)
        case .move(_, let move):
            try box.encode("move", forKey: .what)
            try box.encode(move, forKey: .move)
        case .books, .contacts: break
        }
    }
}

private extension EntryForm {
    /// The accounts, categories, envelopes, contacts and entry it names.
    var names: [String] {
        var all = rows.flatMap { [$0.choice, $0.categoryId] } + [relatedId, payeeContact, share?.categoryId, share?.accountId]
        all += (envelopes ?? []).map(\.envelopeId)
        all += (share?.contacts ?? []).map(\.contactId)
        return all.compactMap { $0 }
    }
}

/// The rules say no, in the server's words.
struct Refused: Error, Equatable {
    let message: String
    init(_ message: String) { self.message = message }
}

/// An id made on the phone, written as the server writes them.
func newId() -> String { UUID().uuidString.lowercased() }

extension Rows {
    /// The books once `action` is made, at `now`, on the day `today`: what the server will make of it, so the pages show
    /// it before the server has it. shared/examples/worked/changes.json holds both to the same outcome. The phone checks
    /// what a form can get wrong; the server checks everything again. Throws `Refused` when the rules say no.
    func with(_ action: Action, now: Date, today: String) throws -> Rows {
        try Changing(rows: self, now: now, today: today).make(action)
    }
}

struct Changing {
    let rows: Rows
    let now: Date
    let today: String
    let accounts: [String: KeptAccount]
    let envelopes: [String: KeptEnvelope]

    init(rows: Rows, now: Date, today: String) {
        self.rows = rows
        self.now = now
        self.today = today
        accounts = Dictionary(rows.accounts.map { ($0.id, $0) }) { _, last in last }
        envelopes = Dictionary(rows.envelopes.map { ($0.id, $0) }) { _, last in last }
    }

    func make(_ action: Action) throws -> Rows {
        var contacts = Dealings(rows: rows, now: now, today: today)
        switch action {
        case .record(let id, let form):
            if rows.entries.contains(where: { $0.id == id }) { throw Refused("this was already saved: check it before saving it again!") }
            if contacts.concerns(form) { return try contacts.record(id, form) }
            let blank = KeptEntry(id: id, date: form.date, payee: nil, comment: nil, relatedId: nil, createdVia: nil, updatedVia: nil,
                                  source: nil, created: moment(0))
            return try ordinary(blank, form)
        case .change(let id, _, let form): 
            let entry = try the(id)
            return contacts.concerns(id) || contacts.concerns(form) ? try contacts.change(entry, form) : try ordinary(entry, form)
        case .delete(let id, _): 
            _ = try the(id)
            return contacts.concerns(id) ? try contacts.delete(id) : erased(id)
        case .categories(let id, _, let parts): return try sortCategories(try the(id), parts)
        case .envelopes(let id, _, let parts):
            let entry = try the(id)
            let lines = lines(of: id)
            return try post(rows, entry, lines, try checked(lines, parts, keep: Set(spends(id).map(\.id))))
        case .move(let id, let form): return try move(id, form)
        case .books(let action): return try Keeping(rows: rows, now: now, today: today).make(action)
        case .contacts(let action): return try contacts.make(action)
        }
    }

    /// Records an entry of finode's own: what an account holds, put right.
    func own(_ entry: KeptEntry, _ lines: [EntryRow]) throws -> Rows {
        try write(entry, EntryForm(kind: "other", date: entry.date, payee: entry.payee, comment: entry.comment, rows: lines))
    }

    /// Moments sort as text, and rows made together keep their order.
    func moment(_ place: Int) -> String { Changing.stamp(now, place) }

    /// A moment as the server writes it: UTC, to the microsecond.
    static func stamp(_ moment: Date, _ place: Int = 0) -> String {
        let micros = Int((moment.timeIntervalSince1970 * 1_000_000).rounded()) + place
        let whole = Date(timeIntervalSince1970: TimeInterval(micros / 1_000_000))
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "UTC")!
        let p = calendar.dateComponents([.year, .month, .day, .hour, .minute, .second], from: whole)
        return String(format: "%04d-%02d-%02dT%02d:%02d:%02d.%06dZ", p.year!, p.month!, p.day!, p.hour!, p.minute!, p.second!, micros % 1_000_000)
    }

    func own(_ key: String) throws -> String {
        guard let id = rows.envelopes.first(where: { $0.systemKey == key })?.id else { throw Refused("envelope not found!") }
        return id
    }

    private func the(_ id: String) throws -> KeptEntry {
        guard let entry = rows.entries.first(where: { $0.id == id }) else { throw Refused("transaction not found") }
        return entry
    }

    private func lines(of id: String) -> [KeptLine] {
        rows.lines.filter { $0.transactionId == id }.sorted { inOrder($0.created + $0.id, $1.created + $1.id) }
    }

    static func value(_ text: String) -> Decimal? { text.contains { !"0123456789.-".contains($0) } ? nil : Decimal(string: text, locale: Locale(identifier: "en_US_POSIX")) }

    /// An amount in a refusal, as the server words it.
    static func plain(_ value: Decimal) -> String {
        NSDecimalNumber(decimal: value).description(withLocale: Locale(identifier: "en_US_POSIX"))
    }

    // MARK: An entry

    /// Writes an entry as its form says it: its rows are accounts and categories, no contacts.
    func ordinary(_ before: KeptEntry, _ form: EntryForm) throws -> Rows {
        var entry = before
        entry.date = form.date
        entry.payee = filled((form.payee ?? "").split(whereSeparator: \.isWhitespace).joined(separator: " "))
        entry.comment = filled((form.comment ?? "").trimmingCharacters(in: .whitespacesAndNewlines))
        entry.relatedId = form.relatedId
        return try write(entry, form)
    }

    private func filled(_ text: String) -> String? { text.isEmpty ? nil : text }

    private func write(_ entry: KeptEntry, _ form: EntryForm) throws -> Rows {
        let lines = try kept(entry.id, form.rows, before: lines(of: entry.id))
        for line in lines { try checkPlaces(amountValue(line.amount)) }
        let spent = spends(entry.id)
        let parts: [Part]
        if let chosen = form.envelopes {
            parts = try checked(lines, chosen, keep: Set(spent.map(\.id)))
        } else {
            parts = spent.isEmpty ? [] : try letsGo(lines, spent) ? [] : spent
        }
        var changed = rows
        changed.entries.removeAll { $0.id == entry.id }
        changed.entries.append(entry)
        changed.lines.removeAll { $0.transactionId == entry.id }
        changed.lines += lines
        return try post(tagged(changed, entry.id, form.tags), entry, lines, parts)
    }

    /// The form's rows as lines. A line on the same account and side (then on the same account) as one there was is that
    /// line, changed.
    private func kept(_ entryId: String, _ form: [EntryRow], before: [KeptLine]) throws -> [KeptLine] {
        if form.count < 2 { throw Refused("transactions must contain at least two postings!") }
        let amounts = try form.map { row -> Decimal in
            guard let amount = Changing.value(row.amount), amount > 0 else { throw Refused("amount must be positive!") }
            return amount
        }
        func total(_ side: String) -> Decimal { zip(form, amounts).filter { $0.0.side == side }.map(\.1).total() }
        if total("debit") != total("credit") { throw Refused("transaction debits and credits must balance!") }
        let targets = try form.map { try $0.choice ?? root($0.side == "debit" ? "Expenses" : "Income") }
        for target in targets {
            guard let account = accounts[target] else { throw Refused("account '\(target)' not found!") }
            if account.closedOn != nil, !before.contains(where: { $0.accountId == target }) {
                throw Refused("\(isCategory(account) ? "category" : "account") '\(account.name)' is closed: reopen it to use it!")
            }
        }
        var left = before
        var taken = [KeptLine?](repeating: nil, count: form.count)
        for exact in [true, false] {
            for i in form.indices where taken[i] == nil {
                guard let at = left.firstIndex(where: { $0.accountId == targets[i] && (!exact || $0.side == form[i].side) }) else { continue }
                taken[i] = left.remove(at: at)
            }
        }
        return form.indices.map { i in
            var line = taken[i] ?? KeptLine(id: newId(), transactionId: entryId, accountId: targets[i], side: "", amount: "", postedOn: nil, created: moment(i + 1))
            line.side = form[i].side
            line.amount = amountText(amounts[i])
            line.postedOn = form[i].postedOn
            return line
        }
    }

    /// An amount may have no more decimals than the currency has (rupees 2, yen 0).
    private func checkPlaces(_ amount: Decimal) throws {
        let currency = rows.profile.currency ?? "INR"
        if Currencies.tooFine(amount, currency) { throw Refused("\(currency) amounts can have at most \(Currencies.places(currency)) decimal places!") }
    }

    private func root(_ name: String) throws -> String {
        guard let id = rows.accounts.first(where: { $0.parentId == nil && $0.name == name })?.id else { throw Refused("account not found!") }
        return id
    }

    private func rootName(_ account: KeptAccount) -> String {
        var current = account
        while let id = current.parentId, let parent = accounts[id] { current = parent }
        return current.name
    }

    private func isCategory(_ account: KeptAccount) -> Bool { account.parentId != nil && Ledger.isCategoryRoot(rootName(account)) }

    /// The books without an entry.
    func erased(_ id: String) -> Rows {
        let moves = Set(rows.moves.filter { $0.transactionId == id }.map(\.id))
        var changed = rows
        changed.entries.removeAll { $0.id == id }
        for i in changed.entries.indices where changed.entries[i].relatedId == id { changed.entries[i].relatedId = nil }
        changed.lines.removeAll { $0.transactionId == id }
        changed.dealings.removeAll { $0.transactionId == id }
        changed.moves.removeAll { moves.contains($0.id) }
        changed.legs.removeAll { moves.contains($0.moveId) }
        return tagged(changed, id, [])
    }

    /// Makes the entry's tags these. A tag exists only while an entry carries it.
    private func tagged(_ rows: Rows, _ id: String, _ names: [String]) -> Rows {
        var changed = rows
        changed.entryTags.removeAll { $0.transactionId == id }
        for name in grouped(names, by: { $0 }).map(\.key) {
            let tag = changed.tags.first { $0.name == name } ?? KeptTag(id: newId(), name: name)
            if !changed.tags.contains(tag) { changed.tags.append(tag) }
            changed.entryTags.append(KeptEntryTag(transactionId: id, tagId: tag.id))
        }
        let used = Set(changed.entryTags.map(\.tagId))
        changed.tags.removeAll { !used.contains($0.id) }
        return changed
    }

    // MARK: Its categories

    private func sortCategories(_ entry: KeptEntry, _ parts: [CategoryPartBody]) throws -> Rows {
        let lines = lines(of: entry.id)
        func sortable(_ line: KeptLine) -> Bool { accounts[line.accountId].map { Ledger.isCategoryRoot(rootName($0)) } == true }
        let sorted = lines.filter(sortable)
        if sorted.isEmpty { throw Refused("this entry is a transfer: it takes no category!") }
        let kinds = Set(sorted.map { rootName(accounts[$0.accountId]!) })
        let expense = kinds.contains("Expenses")
        let side = expense ? "debit" : "credit"
        if kinds.count > 1 || sorted.contains(where: { $0.side != side }) {
            throw Refused("This entry mixes money in and out: change its categories on Edit.")
        }
        if rows.dealings.contains(where: { $0.transactionId == entry.id && $0.purpose != "gift" && $0.purpose != "expense" }) {
            throw Refused("This is part of what you did with a contact: change it from their page.")
        }
        let name = expense ? "Expenses" : "Income"
        for part in parts {
            guard let category = accounts[part.categoryId], isCategory(category) else { throw Refused("category not found") }
            if rootName(category) != name {
                let (theirs, ours) = expense ? ("an income", "an expense") : ("an expense", "an income")
                throw Refused("'\(category.name)' is \(theirs) category: this entry needs \(ours) one!")
            }
            if category.closedOn != nil, !sorted.contains(where: { $0.accountId == category.id }) {
                throw Refused("'\(category.name)' is closed: restore it first, or choose another!")
            }
            try checkPlaces(amountValue(part.amount))
        }
        let total = sorted.map { amountValue($0.amount) }.total(), held = parts.map { amountValue($0.amount) }.total()
        if held > total { throw Refused("the categories hold \(Changing.plain(held)) but the entry is \(Changing.plain(total))!") }
        let posted = sorted.compactMap(\.postedOn).first
        var split = parts.map { EntryRow(choice: $0.categoryId, side: side, amount: $0.amount, postedOn: posted) }
        if total > held { split.append(EntryRow(choice: try root(name), side: side, amount: amountText(total - held), postedOn: posted)) }
        let others = lines.filter { !sortable($0) }.map { EntryRow(choice: $0.accountId, side: $0.side, amount: $0.amount, postedOn: $0.postedOn) }
        // The other lines stay as they are, so the envelopes do not move.
        let now = try kept(entry.id, others + split, before: lines)
        var changed = rows
        changed.lines.removeAll { $0.transactionId == entry.id }
        changed.lines += now
        return changed
    }

    // MARK: Its envelopes

    typealias Part = (id: String, amount: Decimal)

    private func total(_ lines: [KeptLine], _ types: Set<String>) -> Decimal {
        lines.filter { accounts[$0.accountId]?.type.map(types.contains) == true }
            .map { $0.side == "debit" ? amountValue($0.amount) : -amountValue($0.amount) }.total()
    }

    /// What the lines move across the budget's edge: below zero out of it.
    private func flow(_ lines: [KeptLine]) -> Decimal { total(lines, AccountTypes.budget) }

    /// The entry's envelope split as it stands: above zero spent from the envelope, below zero given back to it.
    private func spends(_ entryId: String) -> [Part] {
        guard let move = rows.moves.first(where: { $0.transactionId == entryId }) else { return [] }
        return rows.legs.filter { $0.moveId == move.id && envelopes[$0.envelopeId].map { $0.systemKey == nil } == true }
            .map { ($0.envelopeId, -amountValue($0.amount)) }
    }

    /// An entry's split cut down in proportion to what crosses now, when that is less than its envelopes hold: sharing a
    /// bill leaves only the person's own share to pay for. Nil when it still fits, or there is none.
    func shrunk(_ entryId: String, _ form: [EntryRow]) -> [EnvelopePartBody]? {
        let spent = spends(entryId)
        let flow = flow(form.map { KeptLine(id: "", transactionId: entryId, accountId: $0.choice ?? "", side: $0.side, amount: $0.amount, postedOn: nil, created: "") })
        let held = spent.map(\.amount).total()
        if flow == 0 || (flow < 0) != (held > 0) || abs(held) <= abs(flow) { return nil }
        let parts = shared(abs(flow), spent.map { abs($0.amount) }, places: Currencies.places(rows.profile.currency))
        return zip(spent, parts).filter { $0.1 > 0 }.map { EnvelopePartBody(envelopeId: $0.0.id, amount: amountText($0.1)) }
    }

    /// Whether a split must go because no money crosses the edge any more, or it crosses the other way.
    private func letsGo(_ lines: [KeptLine], _ spent: [Part]) throws -> Bool {
        let flow = flow(lines), held = spent.map(\.amount).total()
        if flow == 0 || (flow < 0) != (held > 0) { return true }
        if abs(held) > abs(flow) {
            throw Refused("the envelopes hold \(Changing.plain(abs(held))) of this entry but only \(Changing.plain(abs(flow))) \(flow < 0 ? "leaves" : "comes into") "
                + "the budget now: change the envelope split too!")
        }
        return false
    }

    /// The parts as they are kept. `keep`: envelopes the entry already uses, which may be closed by now.
    private func checked(_ lines: [KeptLine], _ parts: [EnvelopePartBody], keep: Set<String>) throws -> [Part] {
        let flow = flow(lines)
        let merged = grouped(parts, by: \.envelopeId).map { Part(id: $0.key, amount: $0.items.map { amountValue($0.amount) }.total()) }
        if !merged.isEmpty, flow == 0 {
            throw Refused("this entry moves no money into or out of the budget, so no envelope pays for it or gets it back!")
        }
        for part in merged {
            guard let envelope = envelopes[part.id], envelope.systemKey == nil else { throw Refused("envelope not found!") }
            if envelope.closedOn != nil, !keep.contains(part.id) { throw Refused("'\(envelope.name)' is closed: reopen it to use it!") }
            if part.amount <= 0 { throw Refused("an envelope's part must be more than zero!") }
            let currency = rows.profile.currency
            if Currencies.tooFine(part.amount, currency) { throw Refused("amounts can have at most \(Currencies.places(currency)) decimal places!") }
        }
        let total = merged.map(\.amount).total()
        if total > abs(flow) {
            throw Refused("the envelopes hold \(Changing.plain(total)) but only \(Changing.plain(abs(flow))) \(flow < 0 ? "leaves" : "comes into") the budget in this entry!")
        }
        return flow < 0 ? merged : merged.map { ($0.id, -$0.amount) }
    }

    /// What an entry moves in the budget: what it added to what is owed on Credit goes to Credit Dues, what left Cash to
    /// Outflow, what reached it comes from Inflow, the split says which envelopes paid, and the rest is Unallocated's.
    func legs(_ lines: [KeptLine], _ parts: [Part]) throws -> [Part] {
        let owed = -total(lines, ["liabilities.cards"])
        let cash = flow(lines) + owed
        var legs: [Part] = [(try own(cash < 0 ? "outflow" : "inflow"), -cash), (try own("credit"), owed)] + parts.map { ($0.id, -$0.amount) }
        legs.append((try own("unallocated"), -legs.map(\.amount).total()))
        return legs.filter { $0.amount != 0 }
    }

    /// Writes the entry's move in the budget.
    private func post(_ rows: Rows, _ entry: KeptEntry, _ lines: [KeptLine], _ parts: [Part]) throws -> Rows {
        var changed = rows
        let old = rows.moves.filter { $0.transactionId == entry.id }
        let gone = Set(old.map(\.id))
        changed.moves.removeAll { gone.contains($0.id) }
        changed.legs.removeAll { gone.contains($0.moveId) }
        let legs = try legs(lines, parts)
        if legs.isEmpty { return changed }
        var move = old.first ?? KeptMove(id: newId(), transactionId: entry.id, date: entry.date, note: nil, created: moment(0))
        move.date = entry.date
        changed.moves.append(move)
        changed.legs += legs.map { KeptLeg(id: newId(), moveId: move.id, envelopeId: $0.id, amount: amountText($0.amount)) }
        return changed
    }

    // MARK: Moves between envelopes

    private func move(_ id: String, _ form: MoveForm) throws -> Rows {
        if rows.moves.contains(where: { $0.id == id }) { throw Refused("this was already saved: check it before saving it again!") }
        let from = form.fromEnvelopeId, to = form.toEnvelopeId
        if from == nil, to == nil { throw Refused("choose an envelope to move money into or out of!") }
        if from == to { throw Refused("choose two different envelopes!") }
        for end in [from, to].compactMap({ $0 }) {
            guard let envelope = envelopes[end], envelope.systemKey == nil || envelope.systemKey == "credit" else { throw Refused("envelope not found!") }
            if envelope.closedOn != nil, end == to { throw Refused("'\(envelope.name)' is closed: reopen it to put money in!") }
        }
        guard let amount = Changing.value(form.amount), amount > 0 else { throw Refused("the amount must be positive!") }
        try checkPlaces(amount)
        if let from, form.allowShort != true {
            let held = spare(from, max(form.date, today))
            if amount > held {
                throw Refused("'\(envelopes[from]!.name)' holds only \(amountText(max(held, 0))): taking \(form.amount) would leave it short (say so to do it anyway)!")
            }
        }
        let unallocated = try own("unallocated")
        var changed = rows
        changed.moves.append(KeptMove(id: id, transactionId: nil, date: form.date, note: form.note, created: moment(0)))
        changed.legs.append(KeptLeg(id: newId(), moveId: id, envelopeId: from ?? unallocated, amount: amountText(-amount)))
        changed.legs.append(KeptLeg(id: newId(), moveId: id, envelopeId: to ?? unallocated, amount: amountText(amount)))
        return changed
    }

    /// What an envelope holds on a day and may give; of Credit Dues, only what it holds above what is owed.
    private func spare(_ envelopeId: String, _ day: String) -> Decimal {
        let moves = Dictionary(rows.moves.filter { $0.date <= day }.map { ($0.id, $0) }) { _, last in last }
        let credit = envelopes[envelopeId]?.systemKey == "credit"
        return rows.legs.filter { $0.envelopeId == envelopeId }.compactMap { leg in
            guard let move = moves[leg.moveId], !(credit && move.transactionId != nil) else { return nil }
            return amountValue(leg.amount)
        }.total()
    }
}
