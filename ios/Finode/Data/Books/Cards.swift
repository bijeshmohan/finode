import Foundation

/// A card's bill and billing cycles, as services/ledger/cards.py and AccountService.bill_and_cycle work them out. A line counts
/// by the day the card posts it. Day 31 means the last day of a shorter month.
enum Cards {
    private static let mostCycles = 120
    static let dueSoonDays = 5

    /// The latest statement date on or before a day.
    static func lastStatement(_ statementDay: Int, _ day: CalendarDay) -> CalendarDay {
        let here = day.on(statementDay)
        return here <= day ? here : day.months(-1).on(statementDay)
    }

    static func nextStatement(_ statementDay: Int, _ day: CalendarDay) -> CalendarDay {
        lastStatement(statementDay, day).months(1).on(statementDay)
    }

    /// The statement date that closes the cycle a day falls in; it names the cycle.
    static func cycleEnd(_ statementDay: Int, _ day: CalendarDay) -> CalendarDay {
        lastStatement(statementDay, day) == day ? day : nextStatement(statementDay, day)
    }

    static func cycleStart(_ statementDay: Int, _ end: CalendarDay) -> CalendarDay {
        lastStatement(statementDay, end.days(-1)).days(1)
    }

    static func dueDate(_ statement: CalendarDay, _ statementDay: Int, _ dueDay: Int) -> CalendarDay {
        statement.months(dueDay > statementDay ? 0 : 1).on(dueDay)
    }

    private static func rounded(_ amount: Decimal, _ rule: String) -> Decimal {
        guard rule == "nearest" || rule == "up" else { return amount }
        var value = amount
        var result = Decimal()
        // A bill is never below zero, so .plain is half up.
        NSDecimalRound(&result, &value, 0, rule == "up" ? .up : .plain)
        return result
    }

    /// What lines add to what is owed.
    private static func moved(_ lines: [Line]) -> Decimal {
        lines.reduce(Decimal(0)) { $1.debit ? $0 - $1.amount : $0 + $1.amount }
    }

    static func bill(_ card: KeptAccount, _ lines: [Line], today: CalendarDay) -> CardBill? {
        guard let statementDay = card.statementDay, let dueDay = card.dueDay else { return nil }
        let statement = lastStatement(statementDay, today)
        let counted = lines.filter { $0.posted <= today.iso }
        let since = counted.filter { $0.posted > statement.iso }
        let owed = max(moved(counted.filter { $0.posted <= statement.iso }), 0)
        let paid = since.filter(\.debit).total()
        let billed = rounded(owed, card.billRounding)
        let due = dueDate(statement, statementDay, dueDay)
        return CardBill(bill: amountText(max(billed - paid, 0)), dueDate: due.iso, daysToDue: today.days(until: due),
                        statementDate: statement.iso, owedTotal: amountText(max(moved(counted), 0)),
                        paidSince: amountText(paid), roundedBy: amountText(billed - owed))
    }

    /// The cycle whose statement falls on or after `picked`: the one still open for none, or for a later day.
    static func cycle(_ card: KeptAccount, _ lines: [Line], today: CalendarDay, picked: CalendarDay?) -> CardCycle? {
        guard let statementDay = card.statementDay, let dueDay = card.dueDay else { return nil }
        let current = nextStatement(statementDay, today)
        let end = picked.map { min(cycleEnd(statementDay, $0), current) } ?? current
        let start = cycleStart(statementDay, end)
        let counted = lines.filter { $0.posted <= today.iso }
        let within = counted.filter { $0.posted >= start.iso && $0.posted <= end.iso }
        let first = counted.map(\.posted).min().flatMap { CalendarDay($0) }
        let closed = end != current
        return CardCycle(
            start: start.iso, end: end.iso, current: !closed, latestStatement: end == lastStatement(statementDay, today),
            spent: amountText(within.filter { !$0.debit }.total()), paid: amountText(within.filter(\.debit).total()),
            statementBalance: closed ? amountText(max(moved(counted.filter { $0.posted <= end.iso }), 0)) : nil,
            dueDate: closed ? dueDate(end, statementDay, dueDay).iso : nil,
            previous: first.map { $0 < start } == true ? start.days(-1).iso : nil,
            next: closed ? cycleEnd(statementDay, end.days(1)).iso : nil,
            cycles: choices(statementDay, counted, current, first))
    }

    /// Every cycle from the open one back to the card's first line, and at least six once it has one, newest first.
    private static func choices(_ statementDay: Int, _ lines: [Line], _ current: CalendarDay, _ first: CalendarDay?) -> [CycleChoice] {
        var ends = [current]
        while let first, ends.count < mostCycles {
            let start = cycleStart(statementDay, ends.last!)
            if first >= start, ends.count >= leastBars { break }
            ends.append(start.days(-1))
        }
        var left = lines.sorted { $0.posted < $1.posted }[...]
        var owed = Decimal(0)
        var found: [CycleChoice] = []
        for end in ends.reversed() {
            let start = cycleStart(statementDay, end)
            let through = left.prefix { $0.posted <= end.iso }
            left = left.dropFirst(through.count)
            owed += moved(Array(through))
            found.append(CycleChoice(
                start: start.iso, end: end.iso, current: end == current,
                spent: amountText(through.filter { !$0.debit && $0.posted >= start.iso }.total()),
                statementBalance: end == current ? nil : amountText(max(owed, 0))))
        }
        return found.reversed()
    }
}
