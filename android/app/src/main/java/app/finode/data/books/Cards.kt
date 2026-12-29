package app.finode.data.books

import app.finode.data.api.CardBill
import app.finode.data.api.CardCycle
import app.finode.data.api.CycleChoice
import java.math.BigDecimal
import java.math.RoundingMode
import java.time.LocalDate
import java.time.YearMonth
import java.time.temporal.ChronoUnit

/** A card's bill and billing cycles, as services/ledger/cards.py and AccountService.bill_and_cycle work them out. A line counts
 * by the day the card posts it. Day 31 means the last day of a shorter month. */
object Cards {
    private const val MOST_CYCLES = 120
    const val DUE_SOON_DAYS = 5

    private fun on(month: YearMonth, day: Int): LocalDate = month.atDay(minOf(day, month.lengthOfMonth()))

    /** The latest statement date on or before a day. */
    fun lastStatement(statementDay: Int, day: LocalDate): LocalDate {
        val month = YearMonth.from(day)
        val here = on(month, statementDay)
        return if (here <= day) here else on(month.minusMonths(1), statementDay)
    }

    fun nextStatement(statementDay: Int, day: LocalDate): LocalDate =
        on(YearMonth.from(lastStatement(statementDay, day)).plusMonths(1), statementDay)

    /** The statement date that closes the cycle a day falls in; it names the cycle. */
    fun cycleEnd(statementDay: Int, day: LocalDate): LocalDate =
        if (lastStatement(statementDay, day) == day) day else nextStatement(statementDay, day)

    fun cycleStart(statementDay: Int, end: LocalDate): LocalDate = lastStatement(statementDay, end.minusDays(1)).plusDays(1)

    fun dueDate(statement: LocalDate, statementDay: Int, dueDay: Int): LocalDate =
        on(YearMonth.from(statement).plusMonths(if (dueDay > statementDay) 0 else 1), dueDay)

    private fun rounded(amount: BigDecimal, rule: String): BigDecimal = when (rule) {
        "nearest" -> amount.setScale(0, RoundingMode.HALF_UP).setScale(2)
        "up" -> amount.setScale(0, RoundingMode.CEILING).setScale(2)
        else -> amount
    }

    fun bill(card: AccountRow, lines: List<Line>, today: LocalDate): CardBill? {
        val statementDay = card.statementDay ?: return null
        val dueDay = card.dueDay ?: return null
        val statement = lastStatement(statementDay, today)
        val (day, closes) = today.toString() to statement.toString()
        var owed = ZERO
        var paid = ZERO
        var spent = ZERO
        var total = ZERO
        for (line in lines) {
            if (line.posted > day) continue
            val value = if (line.debit) line.amount.negate() else line.amount
            total += value
            when {
                line.posted <= closes -> owed += value
                line.debit -> paid += line.amount
                else -> spent += line.amount
            }
        }
        owed = owed.max(ZERO)
        val billed = rounded(owed, card.billRounding)
        val due = dueDate(statement, statementDay, dueDay)
        return CardBill(
            bill = (billed - paid).max(ZERO).toPlainString(),
            dueDate = due.toString(),
            daysToDue = ChronoUnit.DAYS.between(today, due).toInt(),
            statementDate = closes,
            owedTotal = total.max(ZERO).toPlainString(),
            spentSince = spent.toPlainString(),
            paidSince = paid.toPlainString(),
            statementDue = billed.toPlainString(),
            roundedBy = (billed - owed).toPlainString(),
        )
    }

    /** The cycle whose statement falls on or after `picked`: the one still open for none, or for a later day. */
    fun cycle(card: AccountRow, lines: List<Line>, today: LocalDate, picked: LocalDate?): CardCycle? {
        val statementDay = card.statementDay ?: return null
        val dueDay = card.dueDay ?: return null
        val current = nextStatement(statementDay, today)
        val end = picked?.let { minOf(cycleEnd(statementDay, it), current) } ?: current
        val start = cycleStart(statementDay, end)
        val counted = lines.filter { it.posted <= today.toString() }
        val within = counted.filter { it.posted >= start.toString() && it.posted <= end.toString() }
        val owed = counted.filter { it.posted <= end.toString() }.fold(ZERO) { sum, l -> if (l.debit) sum - l.amount else sum + l.amount }
        val first = counted.minOfOrNull { it.posted }?.let(LocalDate::parse)
        val closed = end != current
        return CardCycle(
            start = start.toString(),
            end = end.toString(),
            current = !closed,
            latestStatement = end == lastStatement(statementDay, today),
            spent = within.filter { !it.debit }.sum().toPlainString(),
            paid = within.filter { it.debit }.sum().toPlainString(),
            statementBalance = if (closed) owed.max(ZERO).toPlainString() else null,
            dueDate = if (closed) dueDate(end, statementDay, dueDay).toString() else null,
            previous = if (first != null && first < start) start.minusDays(1).toString() else null,
            next = if (closed) cycleEnd(statementDay, end.plusDays(1)).toString() else null,
            cycles = choices(statementDay, counted, current, first),
        )
    }

    /** Every cycle from the open one back to the card's first line, and at least six once it has one, newest first. */
    private fun choices(statementDay: Int, lines: List<Line>, current: LocalDate, first: LocalDate?): List<CycleChoice> {
        val byCycle = lines.groupBy { cycleEnd(statementDay, LocalDate.parse(it.posted)) }
        val ends = mutableListOf(current)
        while (first != null && ends.size < MOST_CYCLES) {
            val start = cycleStart(statementDay, ends.last())
            if (first >= start && ends.size >= LEAST_BARS) break
            ends += start.minusDays(1)
        }
        var owed = byCycle.filterKeys { it < ends.last() }.values.fold(ZERO) { sum, on -> sum + moved(on) }
        return ends.asReversed().map { end ->
            val on = byCycle[end].orEmpty()
            owed += moved(on)
            CycleChoice(
                start = cycleStart(statementDay, end).toString(),
                end = end.toString(),
                current = end == current,
                spent = on.filter { !it.debit }.sum().toPlainString(),
                statementBalance = if (end == current) null else owed.max(ZERO).toPlainString(),
            )
        }.asReversed()
    }

    private fun moved(lines: List<Line>): BigDecimal =
        lines.fold(ZERO) { sum, l -> if (l.debit) sum - l.amount else sum + l.amount }
}

internal fun List<Line>.sum(): BigDecimal = fold(ZERO) { total, line -> total + line.amount }
