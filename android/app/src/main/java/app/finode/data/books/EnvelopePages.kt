package app.finode.data.books

import app.finode.data.api.EnvelopeLine
import app.finode.data.api.EnvelopeMonth
import app.finode.data.api.EnvelopePart
import app.finode.data.api.EnvelopeRowRead
import app.finode.data.api.EnvelopeSplit
import app.finode.data.api.EnvelopeView
import app.finode.data.api.EnvelopesView
import app.finode.data.api.Glance
import app.finode.data.api.HomeView
import java.math.BigDecimal
import java.math.MathContext
import java.math.RoundingMode
import java.time.LocalDate
import java.time.YearMonth

/** The Envelopes page, an envelope's own page and an entry's envelope split (services/budget/envelope.py and
 * repositories/envelope.py). */
class EnvelopePages(private val ledger: Ledger, private val today: LocalDate) {
    /** A move of the person's. An empty side is Unallocated: from empty is a fill, to empty a take-back. */
    private class Fill(val move: MoveRow, val from: String?, val to: String?, val amount: BigDecimal)

    private class Spend(val entryId: String, val date: String, val amount: BigDecimal)

    private class Read(val id: String, val name: String, val balance: BigDecimal, val closed: Boolean, val row: EnvelopeRowRead)

    private val system: Map<String, String> =
        ledger.envelopes.values.filter { it.systemKey != null }.associate { it.systemKey!! to it.id }
    private val own: List<EnvelopeRow> = ledger.envelopes.values.filter { it.systemKey == null }

    /** What has happened in the budget up to today. */
    private val legs: List<Leg> by lazy { today.toString().let { day -> ledger.legs.filter { it.move.date <= day } } }
    private val held: Map<String, BigDecimal> by lazy {
        legs.groupBy { it.envelopeId }.mapValues { (_, on) -> on.total() }
    }

    private fun List<Leg>.total(): BigDecimal = fold(ZERO) { sum, leg -> sum + leg.amount }
    private fun balance(envelopeId: String?): BigDecimal = held[envelopeId] ?: ZERO

    private val fills: List<Fill> by lazy {
        val unallocated = system[UNALLOCATED]
        legs.filter { it.move.entryId == null }.groupBy { it.move.id }.values.mapNotNull { sides ->
            val into = sides.lastOrNull { it.amount.signum() > 0 }
            val from = sides.lastOrNull { it.amount.signum() < 0 }
            if (into == null || from == null) return@mapNotNull null
            Fill(into.move, from.envelopeId.takeIf { it != unallocated }, into.envelopeId.takeIf { it != unallocated }, into.amount)
        }
    }

    /** What entries spent from each envelope, oldest first: above zero spent, below zero given back. */
    private val spends: Map<String, List<Spend>> by lazy {
        val finodes = system.values.toSet()
        legs.filter { it.move.entryId != null && it.envelopeId !in finodes }
            .groupBy({ it.envelopeId }, { Spend(it.move.entryId!!, it.move.date, it.amount.negate()) })
    }

    /** What is owed on Credit accounts, as the entries put it in Credit Dues (the person's own moves aside). */
    private val owed: BigDecimal by lazy {
        legs.filter { it.envelopeId == system[CREDIT] && it.move.entryId != null }.total()
    }

    /** What left the budget in no envelope: of each entry the day, and how much. The part against Opening Balances is no spending, so it waits for no envelope. */
    private val unfiled: Map<String, Pair<String, BigDecimal>> by lazy {
        val edge = setOf(system[INFLOW], system[OUTFLOW], system[CREDIT]) // together, what crossed the budget's edge
        val found = linkedMapOf<String, Pair<String, BigDecimal>>()
        for ((entryId, of) in legs.filter { it.move.entryId != null }.groupBy { it.move.entryId!! }) {
            if (of.filter { it.envelopeId in edge }.total().signum() <= 0) continue
            val taken = of.lastOrNull { it.envelopeId == system[UNALLOCATED] && it.amount.signum() < 0 } ?: continue
            val opening = ledger.linesOf(entryId).filter { it.accountId == ledger.openingBalances }
                .fold(ZERO) { sum, l -> if (l.debit) sum + l.amount else sum - l.amount }
            val left = taken.amount.negate() - opening.max(ZERO)
            if (left.signum() > 0) found[entryId] = of.first().move.date to left
        }
        found
    }

    /** Entries since budgeting started that are not all in envelopes: what is left of each. */
    val waiting: Map<String, BigDecimal> by lazy {
        val started = fills.firstOrNull()?.move?.date ?: return@lazy emptyMap()
        unfiled.filterValues { it.first >= started }.mapValues { it.value.second }
    }

    /** This month at a glance, for the widgets (services/pages/home.py): what is left in envelopes, a short one counting
     * nothing, out of that and what the month spent. */
    fun glance(): HomeView {
        val month = YearMonth.from(today)
        val first = month.atDay(1).toString()
        val spent = own.flatMap { spends[it.id].orEmpty() }.filter { it.date >= first }.fold(ZERO) { sum, s -> sum + s.amount } +
            unfiled.values.filter { it.first >= first }.fold(ZERO) { sum, (_, amount) -> sum + amount }
        val left = own.map { balance(it.id) }.filter { it.signum() > 0 }.fold(ZERO, BigDecimal::add)
        val of = spent + left
        val part = if (of.signum() > 0) spent.divide(of, MathContext(28, RoundingMode.HALF_EVEN)) else ZERO
        val expenses = ledger.rows.lines.asSequence().filter { ledger.root(it.accountId) == "Expenses" }
            .filter { line -> ledger.entriesById[line.entryId]?.let { it.date >= first && it.date <= today.toString() } == true }
            .fold(ZERO) { sum, line -> BigDecimal(line.amount).let { if (line.debit) sum + it else sum - it } }
        return HomeView(
            month = month.toString(),
            spent = expenses.toPlainString(),
            glance = Glance(
                hasBudget = fills.isNotEmpty(),
                left = left.toPlainString(),
                spent = spent.toPlainString(),
                of = of.toPlainString(),
                percent = part.max(BigDecimal.ZERO).min(BigDecimal.ONE).multiply(BigDecimal(100)).toInt(),
            ),
        )
    }

    private fun read(envelope: EnvelopeRow): Read {
        val balance = balance(envelope.id)
        val fill = fills.lastOrNull { it.to == envelope.id && it.from == null }
        val spend = spends[envelope.id]?.lastOrNull { it.amount.signum() > 0 }
        val spentLast = spend != null && (fill == null || spend.date >= fill.move.date)
        val row = EnvelopeRowRead(
            envelopeId = envelope.id,
            name = envelope.name,
            balance = balance.toPlainString(),
            short = balance.signum() < 0,
            toCover = balance.negate().max(ZERO).toPlainString(),
            lastKind = if (spentLast) "spend" else if (fill != null) "fill" else null,
            lastAmount = (if (spentLast) spend?.amount else fill?.amount)?.toPlainString(),
            lastDate = if (spentLast) spend?.date else fill?.move?.date,
            percent = fill?.let { percent(balance, it.amount) },
        )
        return Read(envelope.id, envelope.name, balance, envelope.closedOn != null, row)
    }

    /** How much of its last fill an envelope still holds. */
    private fun percent(balance: BigDecimal, fill: BigDecimal): Int =
        if (balance.signum() <= 0) {
            0
        } else {
            balance.divide(fill, MathContext(28, RoundingMode.HALF_EVEN)).multiply(BigDecimal(100))
                .setScale(0, RoundingMode.HALF_EVEN).min(BigDecimal(100)).toInt()
        }

    /** The open envelopes and the closed ones with something in them: short first (most short first), then fullest first. */
    private val rows: List<Read> by lazy {
        own.map(::read).filter { !it.closed || it.balance.signum() != 0 }.sortedWith(
            compareBy<Read> { !it.row.short }
                .thenBy { if (it.row.short) it.balance else it.balance.negate() }
                .thenBy { it.name.lowercase() },
        )
    }

    /** Credit Dues is short when it holds less than is owed; holding more is not. */
    private fun creditRow(id: String): EnvelopeRowRead {
        val gap = (owed - balance(id)).max(ZERO)
        return EnvelopeRowRead(
            envelopeId = id,
            name = CREDIT_NAME,
            balance = balance(id).toPlainString(),
            short = gap.signum() > 0,
            toCover = gap.toPlainString(),
            owed = owed.toPlainString(),
        )
    }

    /** Credit Dues, for someone with a Credit account of their own, who owes something or has money in it. */
    private val credit: EnvelopeRowRead? by lazy {
        val id = system[CREDIT] ?: return@lazy null
        val used = balance(id).signum() != 0 || owed.signum() != 0 ||
            ledger.accounts.values.any { it.type == "liabilities.cards" && it.contactId == null }
        if (used) creditRow(id) else null
    }

    /** The Envelopes page; [toSort] is how many entries wait for an envelope or a category. */
    fun envelopes(toSort: Int): EnvelopesView {
        val balances = own.map { balance(it.id) }
        // Credit Dues counts for what it holds above what is owed (below zero: short), as a short envelope does.
        val spare = if (credit == null) ZERO else balance(system[CREDIT]) - owed
        val inEnvelopes = balances.fold(ZERO, BigDecimal::add) + spare
        val unallocated = balance(system[UNALLOCATED])
        val short = balances.filter { it.signum() < 0 }.fold(ZERO, BigDecimal::subtract)
        return EnvelopesView(
            unallocated = unallocated.toPlainString(),
            cash = (unallocated + inEnvelopes).toPlainString(),
            inEnvelopes = inEnvelopes.toPlainString(),
            shortTotal = (short + (credit?.let { BigDecimal(it.toCover) } ?: ZERO)).toPlainString(),
            showIntro = fills.isEmpty(),
            hasBudgetAccounts = ledger.accounts.values.any { it.type in BUDGET_TYPES },
            short = rows.filter { it.row.short }.map { it.row },
            rows = rows.filterNot { it.row.short }.map { it.row },
            credit = credit,
            toSort = toSort,
            toFileTotal = waiting.values.fold(ZERO, BigDecimal::add).toPlainString(),
        )
    }

    private fun nameOf(envelopeId: String?): String? =
        if (envelopeId != null && envelopeId == system[CREDIT]) CREDIT_NAME else ledger.envelopes[envelopeId]?.name

    /** A line of a register before its running balance is known. */
    private class Event(val date: String, val amount: BigDecimal, val line: EnvelopeLine)

    private fun event(fill: Fill, envelopeId: String): Event {
        val incoming = fill.to == envelopeId
        val other = if (incoming) fill.from else fill.to
        val amount = if (incoming) fill.amount else fill.amount.negate()
        val kind = if (other == null) (if (incoming) "fill" else "take_back") else if (incoming) "move_in" else "move_out"
        val line = EnvelopeLine(
            date = fill.move.date,
            kind = kind,
            amount = amount.toPlainString(),
            balance = "",
            moveId = fill.move.id,
            otherEnvelopeId = other,
            otherName = nameOf(other),
            note = fill.move.note,
        )
        return Event(fill.move.date, amount, line)
    }

    private fun event(entryId: String, date: String, amount: BigDecimal, kind: String): Event {
        val entry = ledger.entriesById[entryId]
        val line = EnvelopeLine(
            date = date,
            kind = kind,
            amount = amount.toPlainString(),
            balance = "",
            transactionId = entryId,
            payee = entry?.payee,
            note = entry?.comment.takeIf { entry?.payee.isNullOrEmpty() },
        )
        return Event(date, amount, line)
    }

    /** Oldest first. On one day the person's moves come before what entries did; Credit Dues keeps the order of its moves. */
    private fun register(envelopeId: String): List<Event> {
        val moved = fills.filter { envelopeId == it.from || envelopeId == it.to }
        if (envelopeId == system[CREDIT]) {
            val byMove = moved.associateBy { it.move.id }
            return legs.filter { it.envelopeId == envelopeId }.mapNotNull { leg ->
                val entryId = leg.move.entryId ?: return@mapNotNull byMove[leg.move.id]?.let { event(it, envelopeId) }
                event(entryId, leg.move.date, leg.amount, if (leg.amount.signum() > 0) "reserved" else "repaid")
            }
        }
        val spent = spends[envelopeId].orEmpty().groupBy { it.entryId }.map { (entryId, on) ->
            val amount = on.fold(ZERO) { sum, s -> sum + s.amount }
            event(entryId, on.first().date, amount.negate(), if (amount.signum() >= 0) "spend" else "refund")
        }
        return (moved.map { event(it, envelopeId) } + spent).sortedBy { it.date }
    }

    /** An envelope's page (Credit Dues too) in the month [month] (this one by default), or null when there is no such
     * envelope to show. */
    fun envelope(envelopeId: String, month: String? = null): EnvelopeView? {
        val envelope = ledger.envelopes[envelopeId] ?: return null
        val finodes = envelopeId == system[CREDIT]
        if (envelope.systemKey != null && !finodes) return null
        val register = register(envelopeId)
        val picked = pickedMonth(month, today)
        val span = picked.atDay(1).toString()..picked.atEndOfMonth().toString()
        val within = register.filter { it.date in span }
        fun came(vararg kinds: String) = within.filter { it.line.kind in kinds }.fold(ZERO) { sum, e -> sum + e.amount }
        val opening = register.filter { it.date < span.start }.fold(ZERO) { sum, e -> sum + e.amount }
        val closing = within.fold(opening) { sum, e -> sum + e.amount }
        var running = ZERO
        val lines = register.map {
            running += it.amount
            it.line.copy(balance = running.toPlainString())
        }.filter { it.date in span }
        return EnvelopeView(
            envelope = if (finodes) creditRow(envelopeId) else read(envelope).row,
            month = EnvelopeMonth(
                month = picked.toString(),
                current = picked == YearMonth.from(today),
                opening = opening.toPlainString(),
                closing = closing.toPlainString(),
                filled = came("fill", "move_in", "reserved").toPlainString(),
                spent = came(*SPENT.toTypedArray()).negate().toPlainString(),
                movedOut = came("move_out", "take_back").negate().toPlainString(),
            ),
            closed = envelope.closedOn != null,
            system = finodes,
            lines = lines.asReversed(),
            others = rows.filter { it.id != envelopeId && !it.closed }.map { it.row },
            credit = credit.takeUnless { finodes },
            nearest = if (within.isEmpty()) nearestDay(register.map { it.date }, span.start, span.endInclusive, today.toString()) else null,
            months = monthBars(register.map { it.date to if (it.line.kind in SPENT) it.amount.negate() else ZERO }, today),
        )
    }

    private val splitLegs: Map<String, List<Leg>> by lazy {
        val finodes = system.values.toSet()
        ledger.legs.filter { it.move.entryId != null && it.envelopeId !in finodes }.groupBy { it.move.entryId!! }
    }

    /** What an entry took out of Credit Dues, whatever its day (zero when it put money in or left it alone). */
    private fun duesPaid(entryId: String): BigDecimal =
        ledger.legs.filter { it.move.entryId == entryId && it.envelopeId == system[CREDIT] }.total().negate().max(ZERO)

    /** How an entry's money that crossed the budget's edge is split across envelopes. */
    fun split(entryId: String): EnvelopeSplit {
        val flow = ledger.linesOf(entryId).filter { ledger.accounts[it.accountId]?.type in BUDGET_TYPES }
            .fold(ZERO) { sum, l -> if (l.debit) sum + l.amount else sum - l.amount }
        val parts = splitLegs[entryId].orEmpty()
            .map { (nameOf(it.envelopeId) ?: "?") to it }
            .sortedWith(compareByDescending<Pair<String, Leg>> { it.second.amount.abs() }.thenBy { it.first.lowercase() })
        val split = parts.fold(ZERO) { sum, (_, leg) -> sum + leg.amount.abs() }
        return EnvelopeSplit(
            direction = if (flow.signum() < 0) "out" else if (flow.signum() > 0) "in" else "none",
            flow = flow.abs().toPlainString(),
            split = split.toPlainString(),
            left = (flow.abs() - split).toPlainString(),
            parts = parts.map { (name, leg) -> EnvelopePart(leg.envelopeId, name, leg.amount.abs().toPlainString(), balance(leg.envelopeId).toPlainString()) },
            dues = (if (flow.signum() == 0) duesPaid(entryId) else ZERO).toPlainString(),
        )
    }

    private companion object {
        const val UNALLOCATED = "unallocated"
        const val CREDIT = "credit"
        const val INFLOW = "inflow"
        const val OUTFLOW = "outflow"
        const val CREDIT_NAME = "Credit Dues"
        val SPENT = setOf("spend", "refund", "repaid")
    }
}
