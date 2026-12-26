package app.finode.data.books

import app.finode.data.api.CategoryPartBody
import app.finode.data.api.EntryForm
import app.finode.data.api.EntryRow as FormLine
import app.finode.data.api.EnvelopePartBody
import java.math.BigDecimal
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.UUID
import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonClassDiscriminator

/** Something the person did to their books on this phone, as `POST /api/sync` takes it (docs/developer/reference/sync.md):
 * what they did, not the rows it made. The phone names what is new, so it can be changed again before the server has it. */
@OptIn(ExperimentalSerializationApi::class)
@Serializable
@JsonClassDiscriminator("do")
sealed interface Action {
    /** The entry, or the move between envelopes, that this is about. */
    val id: String
}

/** An action on an entry that was there before: [basedOn] is the revision of the books the person was looking at. */
sealed interface OnEntry : Action {
    val basedOn: Long
    fun basedOn(revision: Long): OnEntry
}

@Serializable
@SerialName("record")
data class Record(override val id: String, val form: EntryForm) : Action

@Serializable
@SerialName("change")
data class ChangeEntry(override val id: String, @SerialName("based_on") override val basedOn: Long, val form: EntryForm) : OnEntry {
    override fun basedOn(revision: Long) = copy(basedOn = revision)
}

@Serializable
@SerialName("delete")
data class DeleteEntry(override val id: String, @SerialName("based_on") override val basedOn: Long) : OnEntry {
    override fun basedOn(revision: Long) = copy(basedOn = revision)
}

@Serializable
@SerialName("categories")
data class SortCategories(
    override val id: String,
    @SerialName("based_on") override val basedOn: Long,
    val parts: List<CategoryPartBody>,
) : OnEntry {
    override fun basedOn(revision: Long) = copy(basedOn = revision)
}

@Serializable
@SerialName("envelopes")
data class SortEnvelopes(
    override val id: String,
    @SerialName("based_on") override val basedOn: Long,
    val parts: List<EnvelopePartBody>,
) : OnEntry {
    override fun basedOn(revision: Long) = copy(basedOn = revision)
}

@Serializable
@SerialName("move")
data class MoveMoney(override val id: String, val move: MoveForm) : Action

/** Money into an envelope (from none: Unallocated), between two, or back (to none). */
@Serializable
data class MoveForm(
    val date: String,
    @SerialName("from_envelope_id") val from: String? = null,
    @SerialName("to_envelope_id") val to: String? = null,
    val amount: String,
    val note: String? = null,
    @SerialName("allow_short") val allowShort: Boolean = false,
)

/** The rules say no, in the server's words. */
open class Refused(message: String) : Exception(message)

/** The phone does not do this by itself: it goes to the server while the person waits. */
class NeedsServer(message: String) : Refused(message)

/** The books once [action] is made, [now], on the day [today]: what the server will make of it, so the pages show it
 * before the server has it. shared/examples/worked/changes.json holds both to the same outcome. The phone checks what a
 * form can get wrong; the server checks everything again.
 *
 * @throws Refused when the rules say no; nothing is changed then. */
fun Rows.with(action: Action, now: Instant, today: String): Rows = Changing(this, now, today).make(action)

private class Changing(private val rows: Rows, private val now: Instant, private val today: String) {
    private val accounts = rows.accounts.associateBy { it.id }
    private val envelopes = rows.envelopes.associateBy { it.id }
    private fun own(key: String) = rows.envelopes.first { it.systemKey == key }.id

    fun make(action: Action): Rows = when (action) {
        is Record -> {
            if (rows.entries.any { it.id == action.id }) throw Refused("this was already saved: check it before saving it again!")
            write(entry(EntryRow(action.id, date = action.form.date, created = moment(0)), action.form), action.form)
        }
        is ChangeEntry -> write(entry(the(action.id), action.form), action.form)
        is DeleteEntry -> delete(the(action.id).id)
        is SortCategories -> sortCategories(the(action.id), action.parts)
        is SortEnvelopes -> {
            val entry = the(action.id)
            post(rows, entry, linesOf(entry.id), checked(linesOf(entry.id), action.parts))
        }
        is MoveMoney -> move(action.id, action.move)
    }

    /** Moments sort as text, and rows made together keep their order. */
    private fun moment(place: Int): String = MOMENT.format(now.plusNanos(place * 1000L))

    private fun the(id: String) = rows.entries.firstOrNull { it.id == id } ?: throw Refused("transaction not found")
    private fun linesOf(id: String) = rows.lines.filter { it.entryId == id }.sortedWith(compareBy({ it.created }, { it.id }))

    // ---- an entry --------------------------------------------------------------------------------

    private fun entry(before: EntryRow, form: EntryForm): EntryRow {
        val people = rows.contacts.mapTo(mutableSetOf()) { it.id }
        val owned = rows.dealings.any { it.entryId == before.id && it.purpose != "gift" }
        if (owned || form.share != null || form.payeeContact != null || form.rows.any { it.choice in people || it.categoryId != null }) throw NeedsServer(ONLINE)
        return before.copy(
            date = form.date,
            payee = form.payee?.trim()?.split(SPACES)?.joinToString(" ")?.ifEmpty { null },
            comment = form.comment?.trim()?.ifEmpty { null },
            relatedId = form.relatedId,
        )
    }

    private fun write(entry: EntryRow, form: EntryForm): Rows {
        val before = linesOf(entry.id)
        val lines = kept(entry.id, form.rows, before)
        val spent = spends(entry.id)
        val parts = when {
            form.envelopes != null -> checked(lines, form.envelopes, keep = spent.keys)
            spent.isEmpty() -> emptyMap()
            letsGo(lines, spent) -> emptyMap()
            else -> spent
        }
        val changed = rows.copy(
            entries = rows.entries.filterNot { it.id == entry.id } + entry,
            lines = rows.lines.filterNot { it.entryId == entry.id } + lines,
        )
        return post(changed.tagged(entry.id, form.tags), entry, lines, parts)
    }

    /** The form's rows as lines. A line on the same account and side (then on the same account) as one there was is that
     * line, changed. */
    private fun kept(entryId: String, form: List<FormLine>, before: List<LineRow>): List<LineRow> {
        if (form.size < 2) throw Refused("transactions must contain at least two postings!")
        val amounts = form.map { it.amount.toBigDecimalOrNull() ?: throw Refused("amount must be positive!") }
        if (amounts.any { it.signum() <= 0 }) throw Refused("amount must be positive!")
        fun total(side: String) = form.indices.filter { form[it].side == side }.fold(ZERO) { sum, i -> sum + amounts[i] }
        if (total("debit").compareTo(total("credit")) != 0) throw Refused("transaction debits and credits must balance!")
        val targets = form.map { it.choice ?: root(if (it.side == "debit") "Expenses" else "Income") }
        for (target in targets) {
            val account = accounts[target] ?: throw Refused("account '$target' not found!")
            if (account.closedOn != null && before.none { it.accountId == target }) {
                val what = if (isCategory(account)) "category" else "account"
                throw Refused("$what '${account.name}' is closed: reopen it to use it!")
            }
        }
        val left = before.toMutableList()
        val taken = arrayOfNulls<LineRow>(form.size)
        for (exact in listOf(true, false)) for (i in form.indices) {
            if (taken[i] != null) continue
            taken[i] = left.firstOrNull { it.accountId == targets[i] && (!exact || it.side == form[i].side) }?.also(left::remove)
        }
        return form.mapIndexed { i, row ->
            val line = taken[i] ?: LineRow(newId(), entryId, targets[i], row.side, row.amount, created = moment(i + 1))
            line.copy(side = row.side, amount = amounts[i].money(), postedOn = row.postedOn)
        }
    }

    private fun root(name: String) = rows.accounts.first { it.parentId == null && it.name == name }.id
    private fun rootOf(account: AccountRow): AccountRow = generateSequence(account) { it.parentId?.let(accounts::get) }.last()
    private fun isCategory(account: AccountRow) = account.parentId != null && rootOf(account).name in CATEGORY_ROOTS

    private fun delete(id: String): Rows {
        if (rows.dealings.any { it.entryId == id && it.purpose != "gift" }) throw NeedsServer(ONLINE)
        val moves = rows.moves.filter { it.entryId == id }.mapTo(mutableSetOf()) { it.id }
        return rows.copy(
            entries = rows.entries.filterNot { it.id == id }.map { if (it.relatedId == id) it.copy(relatedId = null) else it },
            lines = rows.lines.filterNot { it.entryId == id },
            dealings = rows.dealings.filterNot { it.entryId == id },
            moves = rows.moves.filterNot { it.id in moves },
            legs = rows.legs.filterNot { it.moveId in moves },
        ).tagged(id, emptyList())
    }

    /** Makes the entry's tags these. A tag exists only while an entry carries it. */
    private fun Rows.tagged(id: String, names: List<String>): Rows {
        val known = tags.associateBy { it.name }
        val wanted = names.distinct().map { known[it] ?: TagRow(newId(), it) }
        val on = entryTags.filterNot { it.entryId == id } + wanted.map { EntryTagRow(id, it.id) }
        val used = on.mapTo(mutableSetOf()) { it.tagId }
        return copy(tags = (tags + wanted).distinctBy { it.id }.filter { it.id in used }, entryTags = on)
    }

    // ---- its categories --------------------------------------------------------------------------

    private fun sortCategories(entry: EntryRow, parts: List<CategoryPartBody>): Rows {
        val lines = linesOf(entry.id)
        val sorted = lines.filter { line -> accounts[line.accountId]?.let { rootOf(it).name in CATEGORY_ROOTS } == true }
        if (sorted.isEmpty()) throw Refused("this entry is a transfer: it takes no category!")
        val kinds = sorted.mapTo(mutableSetOf()) { rootOf(accounts.getValue(it.accountId)).name }
        val expense = "Expenses" in kinds
        if (kinds.size > 1 || sorted.any { it.debit != expense }) {
            throw Refused("This entry mixes money in and out: change its categories on Edit.")
        }
        if (rows.dealings.any { it.entryId == entry.id && it.purpose != "gift" && it.purpose != "expense" }) {
            throw Refused("This is part of what you did with a person: change it from their page.")
        }
        val name = if (expense) "Expenses" else "Income"
        for (part in parts) {
            val category = accounts[part.categoryId]?.takeIf(::isCategory) ?: throw Refused("category not found")
            if (rootOf(category).name != name) {
                val (theirs, ours) = if (expense) "an income" to "an expense" else "an expense" to "an income"
                throw Refused("'${category.name}' is $theirs category: this entry needs $ours one!")
            }
            if (category.closedOn != null && sorted.none { it.accountId == category.id }) {
                throw Refused("'${category.name}' is closed: restore it first, or choose another!")
            }
        }
        val total = sorted.fold(ZERO) { sum, l -> sum + BigDecimal(l.amount) }
        val held = parts.fold(ZERO) { sum, p -> sum + BigDecimal(p.amount) }
        if (held > total) throw Refused("the categories hold ${held.plain()} but the entry is ${total.plain()}!")
        val side = if (expense) "debit" else "credit"
        val posted = sorted.firstNotNullOfOrNull { it.postedOn }
        val split = parts.map { FormLine(it.categoryId, side, it.amount, postedOn = posted) } +
            if (total > held) listOf(FormLine(root(name), side, (total - held).toPlainString(), postedOn = posted)) else emptyList()
        val others = (lines - sorted.toSet()).map { FormLine(it.accountId, it.side, it.amount, postedOn = it.postedOn) }
        // The other lines stay as they are, so the envelopes do not move.
        return rows.copy(lines = rows.lines.filterNot { it.entryId == entry.id } + kept(entry.id, others + split, lines))
    }

    // ---- its envelopes ---------------------------------------------------------------------------

    private fun total(lines: List<LineRow>, types: Set<String>): BigDecimal = lines.fold(ZERO) { sum, line ->
        val amount = BigDecimal(line.amount)
        if (accounts[line.accountId]?.type !in types) sum else if (line.debit) sum + amount else sum - amount
    }

    /** What the lines move across the budget's edge: below zero out of it. */
    private fun flow(lines: List<LineRow>) = total(lines, BUDGET_TYPES)

    /** The entry's envelope split as it stands: above zero spent from the envelope, below zero given back to it. */
    private fun spends(entryId: String): Map<String, BigDecimal> {
        val move = rows.moves.firstOrNull { it.entryId == entryId } ?: return emptyMap()
        return rows.legs.filter { it.moveId == move.id && envelopes[it.envelopeId]?.systemKey == null }
            .associate { it.envelopeId to ZERO - BigDecimal(it.amount) }
    }

    /** Whether a split must go because no money crosses the edge any more, or it crosses the other way. */
    private fun letsGo(lines: List<LineRow>, spent: Map<String, BigDecimal>): Boolean {
        val flow = flow(lines)
        val held = spent.values.fold(ZERO, BigDecimal::add)
        if (flow.signum() == 0 || (flow.signum() < 0) != (held.signum() > 0)) return true
        if (held.abs() > flow.abs()) {
            val what = if (flow.signum() < 0) "leaves" else "comes into"
            throw Refused(
                "the envelopes hold ${held.abs().plain()} of this entry but only ${flow.abs().plain()} $what the budget now: " +
                    "change the envelope split too!",
            )
        }
        return false
    }

    /** The parts as they are kept. [keep]: envelopes the entry already uses, which may be closed by now. */
    private fun checked(lines: List<LineRow>, parts: List<EnvelopePartBody>, keep: Set<String> = emptySet()): Map<String, BigDecimal> {
        val flow = flow(lines)
        val merged = parts.groupBy({ it.envelopeId }, { BigDecimal(it.amount) }).mapValues { (_, all) -> all.fold(ZERO, BigDecimal::add) }
        if (merged.isNotEmpty() && flow.signum() == 0) {
            throw Refused("this entry moves no money into or out of the budget, so no envelope pays for it or gets it back!")
        }
        for ((id, amount) in merged) {
            val envelope = envelopes[id]?.takeIf { it.systemKey == null } ?: throw Refused("envelope not found!")
            if (envelope.closedOn != null && id !in keep) throw Refused("'${envelope.name}' is closed: reopen it to use it!")
            if (amount.signum() <= 0) throw Refused("an envelope's part must be more than zero!")
        }
        val total = merged.values.fold(ZERO, BigDecimal::add)
        if (total > flow.abs()) {
            val what = if (flow.signum() < 0) "leaves" else "comes into"
            throw Refused("the envelopes hold ${total.plain()} but only ${flow.abs().plain()} $what the budget in this entry!")
        }
        return if (flow.signum() < 0) merged else merged.mapValues { ZERO - it.value }
    }

    /** Writes the entry's move in the budget: what it added to what is owed on Credit goes to Credit Dues, what left Cash
     * to Outflow, what reached it comes from Inflow, the split says which envelopes paid, and the rest is Unallocated's. */
    private fun post(on: Rows, entry: EntryRow, lines: List<LineRow>, parts: Map<String, BigDecimal>): Rows {
        val old = on.moves.filter { it.entryId == entry.id }
        val gone = old.mapTo(mutableSetOf()) { it.id }
        val owed = ZERO - total(lines, setOf("liabilities.cards"))
        val cash = flow(lines) + owed
        val legs = linkedMapOf<String, BigDecimal>()
        if (cash.signum() != 0) legs[own(if (cash.signum() < 0) "outflow" else "inflow")] = ZERO - cash
        legs[own("credit")] = owed
        for ((id, amount) in parts) legs[id] = (legs[id] ?: ZERO) - amount
        legs[own("unallocated")] = ZERO - legs.values.fold(ZERO, BigDecimal::add)
        val real = legs.filterValues { it.signum() != 0 }
        val move = (old.firstOrNull() ?: MoveRow(newId(), entry.id, entry.date, created = moment(0))).copy(date = entry.date)
        return on.copy(
            moves = on.moves.filterNot { it.id in gone } + if (real.isEmpty()) emptyList() else listOf(move),
            legs = on.legs.filterNot { it.moveId in gone } + real.map { (id, amount) -> LegRow(newId(), move.id, id, amount.money()) },
        )
    }

    // ---- moves between envelopes -----------------------------------------------------------------

    private fun move(id: String, form: MoveForm): Rows {
        if (rows.moves.any { it.id == id }) throw Refused("this was already saved: check it before saving it again!")
        if (form.from == null && form.to == null) throw Refused("choose an envelope to move money into or out of!")
        if (form.from == form.to) throw Refused("choose two different envelopes!")
        for (end in listOfNotNull(form.from, form.to)) {
            val envelope = envelopes[end]?.takeIf { it.systemKey == null || it.systemKey == "credit" } ?: throw Refused("envelope not found!")
            if (envelope.closedOn != null && end == form.to) throw Refused("'${envelope.name}' is closed: reopen it to put money in!")
        }
        val amount = form.amount.toBigDecimalOrNull() ?: ZERO
        if (amount.signum() <= 0) throw Refused("the amount must be positive!")
        if (form.from != null && !form.allowShort) {
            val held = spare(form.from, maxOf(form.date, today))
            if (amount > held) {
                throw Refused(
                    "'${envelopes.getValue(form.from).name}' holds only ${held.max(ZERO).plain(2)}: taking ${amount.toPlainString()} " +
                        "would leave it short (say so to do it anyway)!",
                )
            }
        }
        val move = MoveRow(id, null, form.date, form.note, moment(0))
        val legs = listOf((form.from ?: own("unallocated")) to ZERO - amount, (form.to ?: own("unallocated")) to amount)
        return rows.copy(moves = rows.moves + move, legs = rows.legs + legs.map { (end, sum) -> LegRow(newId(), id, end, sum.money()) })
    }

    /** What an envelope holds on a day and may give; of Credit Dues, only what it holds above what is owed. */
    private fun spare(envelopeId: String, day: String): BigDecimal {
        val moves = rows.moves.filter { it.date <= day }.associateBy { it.id }
        val credit = envelopes[envelopeId]?.systemKey == "credit"
        return rows.legs.filter { it.envelopeId == envelopeId }.fold(ZERO) { sum, leg ->
            val move = moves[leg.moveId]
            if (move == null || (credit && move.entryId != null)) sum else sum + BigDecimal(leg.amount)
        }
    }
}

private const val ONLINE = "an entry with a person on it can only be saved while you are online!"
private val SPACES = Regex("\\s+")
private val MOMENT: DateTimeFormatter = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss.SSSSSS'Z'").withZone(ZoneOffset.UTC)

internal fun newId(): String = UUID.randomUUID().toString()

/** An amount as the feed writes it: two decimals, more only when it has them. */
private fun BigDecimal.money(): String = stripTrailingZeros().let { if (it.scale() < 2) it.setScale(2) else it }.toPlainString()

/** An amount in a refusal, as the server words it. */
private fun BigDecimal.plain(places: Int = 0): String = stripTrailingZeros().let { if (it.scale() < places) it.setScale(places) else it }.toPlainString()
