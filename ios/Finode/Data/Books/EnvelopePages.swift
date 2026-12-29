import Foundation

/// The Envelopes page, an envelope's own page and an entry's envelope split (services/budget/envelope.py and
/// repositories/envelope.py).
struct EnvelopePages {
    /// A move of the person's. An empty side is Unallocated: from empty is a fill, to empty a take-back.
    private struct Fill {
        let move: KeptMove
        let from: String?
        let to: String?
        let amount: Decimal
    }

    private struct Read {
        let name: String
        let balance: Decimal
        let closed: Bool
        let row: EnvelopeRowRead
    }

    private static let creditName = "Credit Dues"

    private let ledger: Ledger
    private let today: CalendarDay
    /// finode's own envelopes, by key.
    private let system: [String: String]
    /// What has happened in the budget up to today.
    private let legs: [Leg]
    private let held: [String: Decimal]
    private let fills: [Fill]
    /// What entries spent from each envelope, oldest first (a leg below zero is money spent).
    private let spends: [String: [Leg]]
    /// What is owed on Credit accounts, as the entries put it in Credit Dues (the person's own moves aside).
    private let owed: Decimal

    init(ledger: Ledger, today: CalendarDay) {
        self.ledger = ledger
        self.today = today
        let system = Dictionary(ledger.envelopes.values.compactMap { e in e.systemKey.map { ($0, e.id) } }) { _, last in last }
        self.system = system
        let day = today.iso
        legs = ledger.legs.filter { $0.move.date <= day }
        held = Dictionary(grouping: legs) { $0.envelopeId }.mapValues { $0.map(\.amount).total() }
        func own(_ leg: Leg) -> String? { leg.envelopeId == system["unallocated"] ? nil : leg.envelopeId }
        fills = grouped(legs.filter { $0.move.transactionId == nil }) { $0.move.id }.compactMap { _, sides in
            guard let into = sides.last(where: { $0.amount > 0 }), let from = sides.last(where: { $0.amount < 0 }) else { return nil }
            return Fill(move: into.move, from: own(from), to: own(into), amount: into.amount)
        }
        let finodes = Set(system.values)
        spends = Dictionary(grouping: legs.filter { $0.move.transactionId != nil && !finodes.contains($0.envelopeId) }) { $0.envelopeId }
        owed = legs.filter { $0.envelopeId == system["credit"] && $0.move.transactionId != nil }.map(\.amount).total()
    }

    private func balance(_ envelopeId: String?) -> Decimal { envelopeId.flatMap { held[$0] } ?? 0 }

    /// Entries since budgeting started that are not all in envelopes: what is left of each.
    func waiting() -> [String: Decimal] {
        guard let started = fills.first?.move.date else { return [:] }
        return unfiled().filter { $0.value.date >= started }.mapValues(\.amount)
    }

    /// This month at a glance, for the widgets (services/pages/home.py): what is left in envelopes, a short one counting
    /// nothing, out of that and what the month spent.
    func glance() -> HomeView {
        let month = String(today.iso.prefix(7)), first = month + "-01"
        let mine = ledger.envelopes.values.filter { $0.systemKey == nil }
        let spent = mine.flatMap { spends[$0.id] ?? [] }.filter { $0.move.date >= first }.map { -$0.amount }.total()
            + unfiled().values.filter { $0.date >= first }.map(\.amount).total()
        let left = mine.map { balance($0.id) }.filter { $0 > 0 }.total()
        let of = spent + left
        var part = of > 0 ? min(max(spent / of, 0), 1) * 100 : 0, percent = Decimal()
        NSDecimalRound(&percent, &part, 0, .down)
        let expenses = ledger.rows.entries.filter { $0.date >= first && $0.date <= today.iso }.flatMap { ledger.lines(of: $0.id) }
            .filter { ledger.root($0.accountId) == "Expenses" }.map { $0.debit ? $0.amount : -$0.amount }.total()
        return HomeView(
            month: month, spent: amountText(expenses),
            glance: Glance(hasBudget: !fills.isEmpty, left: amountText(left), spent: amountText(spent), of: amountText(of),
                           percent: NSDecimalNumber(decimal: percent).intValue,
                           pace: Int((100 * Double(today.day) / Double(CalendarDay.length(today.year, today.month))).rounded())))
    }

    /// What left the budget in no envelope: of each entry the day, and how much. The part against Opening Balances is no
    /// spending, so it waits for no envelope.
    private func unfiled() -> [String: (date: String, amount: Decimal)] {
        let edge = Set(["inflow", "outflow", "credit"].compactMap { system[$0] }) // together, what crossed the budget's edge
        var found: [String: (date: String, amount: Decimal)] = [:]
        for (entryId, on) in grouped(legs.filter { $0.move.transactionId != nil }, by: { $0.move.transactionId! }) {
            guard on.filter({ edge.contains($0.envelopeId) }).map(\.amount).total() > 0,
                  let taken = on.last(where: { $0.envelopeId == system["unallocated"] && $0.amount < 0 }) else { continue }
            let opening = ledger.lines(of: entryId).filter { $0.accountId == ledger.openingBalances }
                .map { $0.debit ? $0.amount : -$0.amount }.total()
            let left = -taken.amount - max(opening, 0)
            if left > 0 { found[entryId] = (on[0].move.date, left) }
        }
        return found
    }

    private func read(_ envelope: KeptEnvelope) -> Read {
        let balance = balance(envelope.id)
        let fill = fills.last { $0.to == envelope.id && $0.from == nil }
        var last = fill.map { ("fill", $0.amount, $0.move.date) }
        if let spend = spends[envelope.id]?.last(where: { $0.amount < 0 }), fill.map({ spend.move.date >= $0.move.date }) ?? true {
            last = ("spend", -spend.amount, spend.move.date)
        }
        let row = EnvelopeRowRead(
            envelopeId: envelope.id, name: envelope.name, balance: amountText(balance), short: balance < 0,
            toCover: amountText(max(-balance, 0)), lastKind: last?.0, lastAmount: last.map { amountText($0.1) }, lastDate: last?.2,
            percent: fill.map { EnvelopePages.percent(balance, of: $0.amount) })
        return Read(name: envelope.name, balance: balance, closed: envelope.closedOn != nil, row: row)
    }

    /// How much of its last fill an envelope still holds.
    private static func percent(_ balance: Decimal, of fill: Decimal) -> Int {
        guard balance > 0 else { return 0 }
        var share = balance / fill * 100, whole = Decimal()
        NSDecimalRound(&whole, &share, 0, .bankers)
        return NSDecimalNumber(decimal: min(whole, 100)).intValue
    }

    /// The open envelopes and the closed ones with something in them: short first (most short first), then fullest first.
    private func reads() -> [Read] {
        ledger.envelopes.values.filter { $0.systemKey == nil }.map(read).filter { !$0.closed || $0.balance != 0 }.sorted { a, b in
            if a.row.short != b.row.short { return a.row.short }
            if a.balance != b.balance { return a.row.short ? a.balance < b.balance : a.balance > b.balance }
            return inOrder(a.name.lowercased(), b.name.lowercased())
        }
    }

    /// Credit Dues is short when it holds less than is owed; holding more is not.
    private func creditRow(_ id: String) -> EnvelopeRowRead {
        let gap = max(owed - balance(id), 0)
        return EnvelopeRowRead(envelopeId: id, name: EnvelopePages.creditName, balance: amountText(balance(id)), short: gap > 0,
                               toCover: amountText(gap), owed: amountText(owed))
    }

    /// Credit Dues, for someone with a Credit account of their own, who owes something or has money in it.
    private func credit() -> EnvelopeRowRead? {
        guard let id = system["credit"] else { return nil }
        let used = balance(id) != 0 || owed != 0
            || ledger.accounts.values.contains { $0.type == "liabilities.cards" && $0.contactId == nil }
        return used ? creditRow(id) : nil
    }

    /// The Envelopes page; `toSort` is how many entries wait for an envelope or a category.
    func envelopes(toSort: Int) -> EnvelopesView {
        let balances = ledger.envelopes.values.filter { $0.systemKey == nil }.map { balance($0.id) }
        let credit = credit(), rows = reads().map(\.row)
        // Credit Dues counts for what it holds above what is owed (below zero: short), as a short envelope does.
        let inEnvelopes = balances.total() + (credit == nil ? 0 : balance(system["credit"]) - owed)
        let unallocated = balance(system["unallocated"])
        let short = -balances.filter { $0 < 0 }.total() + amountValue(credit?.toCover ?? "0")
        return EnvelopesView(
            unallocated: amountText(unallocated), cash: amountText(unallocated + inEnvelopes), inEnvelopes: amountText(inEnvelopes),
            shortTotal: amountText(short), showIntro: fills.isEmpty,
            hasBudgetAccounts: ledger.accounts.values.contains { $0.type.map(AccountTypes.budget.contains) ?? false },
            short: rows.filter(\.short), rows: rows.filter { !$0.short }, credit: credit, toSort: toSort,
            toFileTotal: amountText(waiting().values.total()))
    }

    private func name(_ envelopeId: String?) -> String? {
        guard let envelopeId else { return nil }
        return envelopeId == system["credit"] ? EnvelopePages.creditName : ledger.envelopes[envelopeId]?.name
    }

    /// A line of a register before its running balance is known.
    private struct Event {
        let date: String
        let kind: String
        let amount: Decimal
        var fill: Fill?
        var entryId: String?
    }

    private func event(_ fill: Fill, in envelopeId: String) -> Event {
        let into = fill.to == envelopeId
        let kind = (into ? fill.from : fill.to) == nil ? (into ? "fill" : "take_back") : into ? "move_in" : "move_out"
        return Event(date: fill.move.date, kind: kind, amount: into ? fill.amount : -fill.amount, fill: fill)
    }

    private func line(_ event: Event, in envelopeId: String, balance: Decimal) -> EnvelopeLine {
        if let fill = event.fill {
            let other = fill.to == envelopeId ? fill.from : fill.to
            return EnvelopeLine(date: event.date, kind: event.kind, amount: amountText(event.amount), balance: amountText(balance),
                                moveId: fill.move.id, otherEnvelopeId: other, otherName: name(other), note: fill.move.note)
        }
        let entry = event.entryId.flatMap { ledger.entriesById[$0] }
        return EnvelopeLine(date: event.date, kind: event.kind, amount: amountText(event.amount), balance: amountText(balance),
                            note: (entry?.payee ?? "").isEmpty ? entry?.comment : nil, transactionId: event.entryId, payee: entry?.payee)
    }

    /// Oldest first. On one day the person's moves come before what entries did; Credit Dues keeps the order of its moves.
    private func register(_ envelopeId: String) -> [Event] {
        let moved = fills.filter { $0.from == envelopeId || $0.to == envelopeId }
        if envelopeId == system["credit"] {
            let byMove = Dictionary(moved.map { ($0.move.id, $0) }) { _, last in last }
            return legs.filter { $0.envelopeId == envelopeId }.compactMap { leg in
                guard let entryId = leg.move.transactionId else { return byMove[leg.move.id].map { event($0, in: envelopeId) } }
                return Event(date: leg.move.date, kind: leg.amount > 0 ? "reserved" : "repaid", amount: leg.amount, entryId: entryId)
            }
        }
        let spent = grouped(spends[envelopeId] ?? []) { $0.move.transactionId! }.map { entryId, on in
            let amount = on.map(\.amount).total()
            return Event(date: on[0].move.date, kind: amount <= 0 ? "spend" : "refund", amount: amount, entryId: entryId)
        }
        let all = moved.map { event($0, in: envelopeId) } + spent
        return all.enumerated().sorted { ($0.element.date, $0.offset) < ($1.element.date, $1.offset) }.map(\.element)
    }

    /// An envelope's page (Credit Dues too) in the month `month` (this one by default), or nil when there is no such
    /// envelope to show.
    func envelope(_ envelopeId: String, month: String? = nil) -> EnvelopeView? {
        guard let envelope = ledger.envelopes[envelopeId] else { return nil }
        let finodes = envelopeId == system["credit"]
        guard envelope.systemKey == nil || finodes else { return nil }
        let register = register(envelopeId)
        let picked = CalendarDay.month(month, today: today)
        let (first, last) = (picked.iso, picked.lastOfMonth.iso)
        let within = register.filter { $0.date >= first && $0.date <= last }
        func came(_ kinds: String...) -> Decimal { within.filter { kinds.contains($0.kind) }.map(\.amount).total() }
        let opening = register.filter { $0.date < first }.map(\.amount).total()
        var running = Decimal(0)
        let lines = register.map { event -> EnvelopeLine in
            running += event.amount
            return line(event, in: envelopeId, balance: running)
        }
        return EnvelopeView(
            envelope: finodes ? creditRow(envelopeId) : read(envelope).row,
            month: EnvelopeMonth(
                month: picked.monthText, current: picked == today.firstOfMonth, opening: amountText(opening),
                closing: amountText(opening + within.map(\.amount).total()), filled: amountText(came("fill", "move_in", "reserved")),
                spent: amountText(-came("spend", "refund", "repaid")), movedOut: amountText(-came("move_out", "take_back"))),
            closed: envelope.closedOn != nil, system: finodes, lines: lines.filter { $0.date >= first && $0.date <= last }.reversed(),
            others: reads().filter { !$0.closed && $0.row.envelopeId != envelopeId }.map(\.row), credit: finodes ? nil : credit(),
            nearest: within.isEmpty ? nearestDay(register.map(\.date), first, last, today: today.iso) : nil,
            months: monthBars(register.map { ($0.date, ["spend", "refund", "repaid"].contains($0.kind) ? -$0.amount : 0) }, today: today))
    }

    /// What an entry took out of Credit Dues, whatever its day (zero when it put money in or left it alone).
    private func duesPaid(_ entryId: String) -> Decimal {
        max(-ledger.legs.filter { $0.move.transactionId == entryId && $0.envelopeId == system["credit"] }.map(\.amount).total(), 0)
    }

    /// How an entry's money that crossed the budget's edge is split across envelopes, whatever its day.
    func split(_ entryId: String) -> EnvelopeSplit {
        let flow = ledger.lines(of: entryId)
            .filter { ledger.accounts[$0.accountId]?.type.map(AccountTypes.budget.contains) ?? false }
            .map { $0.debit ? $0.amount : -$0.amount }.total()
        let finodes = Set(system.values)
        let parts = ledger.legs.filter { $0.move.transactionId == entryId && !finodes.contains($0.envelopeId) }
            .map { (id: $0.envelopeId, name: name($0.envelopeId) ?? "?", amount: abs($0.amount)) }
            .sorted { $0.amount != $1.amount ? $0.amount > $1.amount : inOrder($0.name.lowercased(), $1.name.lowercased()) }
        let split = parts.map(\.amount).total()
        return EnvelopeSplit(
            direction: flow < 0 ? "out" : flow > 0 ? "in" : "none", flow: amountText(abs(flow)), split: amountText(split),
            left: amountText(abs(flow) - split),
            parts: parts.map { EnvelopePart(envelopeId: $0.id, name: $0.name, amount: amountText($0.amount), balance: amountText(balance($0.id))) },
            dues: amountText(flow == 0 ? duesPaid(entryId) : 0))
    }
}
