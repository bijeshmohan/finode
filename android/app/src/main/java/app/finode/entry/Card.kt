package app.finode.entry

import app.finode.api.EntryRow
import app.finode.api.EnvelopePartBody
import app.finode.api.FormRow
import app.finode.api.PickGroup
import app.finode.api.PickOption
import app.finode.money.cleanAmount
import kotlinx.serialization.Serializable
import java.math.BigDecimal
import java.util.UUID

// The Add screen's card (2026-12-24, the owner's choice): the accounts, the category and the envelope of an entry, a row
// each, or several with an amount each. Everything here is worked out from what was chosen and typed; the server checks
// that the sides add up. A category never picks an envelope: the two are unrelated.

/** A part of the card. FROM and TO are the entry's sides; one of them is the category of an expense or an income. */
enum class Part { FROM, TO, ENVELOPES }

/** A row someone chose: an account, a category or an envelope. */
@Serializable
data class CardRow(
    val choice: String,
    /** What was typed for it. The last row nobody typed an amount for takes the rest, so one row is the whole amount. */
    val amount: String = "",
    /** The day the account posts its line, when it is not the entry's own. */
    val postsOn: String? = null,
    val id: String = UUID.randomUUID().toString(),
)

/** What was chosen and typed. */
@Serializable
data class EntryCard(
    val kind: Kind = Kind.EXPENSE,
    val total: String = "",
    val from: List<CardRow> = emptyList(),
    val to: List<CardRow> = emptyList(),
    val envelopes: List<CardRow> = emptyList(),
) {
    operator fun get(part: Part): List<CardRow> = when (part) {
        Part.FROM -> from
        Part.TO -> to
        Part.ENVELOPES -> envelopes
    }

    fun with(part: Part, rows: List<CardRow>): EntryCard = when (part) {
        Part.FROM -> copy(from = rows)
        Part.TO -> copy(to = rows)
        Part.ENVELOPES -> copy(envelopes = rows)
    }

    /** One row changed, wherever it is. */
    fun changed(part: Part, row: String, change: (CardRow) -> CardRow): EntryCard = with(part, this[part].map { if (it.id == row) change(it) else it })

    /** Another kind: what it does not offer is unchosen, and the envelopes with it (the money goes another way). */
    fun turned(next: Kind, groups: List<PickGroup>): EntryCard {
        if (next == kind) return this
        fun kept(part: Part): List<CardRow> {
            val options = offered(side(next, part), groups).flatMapTo(mutableSetOf()) { g -> g.options.map { it.id } }
            return this[part].filter { it.choice in options }
        }
        return copy(kind = next, from = kept(Part.FROM), to = kept(Part.TO), envelopes = emptyList())
    }

    /** A transfer turned round. */
    fun swapped(): EntryCard = copy(from = to, to = from, envelopes = emptyList())

    /** [id] chosen on a row, or on the one still open ([row] null). */
    fun chosen(id: String, part: Part, row: String?): EntryCard =
        if (this[part].any { it.id == row }) changed(part, row.orEmpty()) { it.copy(choice = id) } else with(part, this[part] + CardRow(id))

    /** The ones ticked become the rows: those already there keep their amounts. Where one went and every other has its
     * amount, the last takes what it left. */
    fun ticked(ids: List<String>, part: Part): EntryCard {
        val kept = this[part].filter { it.choice in ids }
        val rows = kept + ids.filter { id -> kept.none { it.choice == id } }.map { CardRow(it) }
        val opens = (kept.size < this[part].size || rows.size == 1) && rows.isNotEmpty() && rows.all { it.amount.isNotEmpty() }
        return with(part, if (opens) rows.dropLast(1) + rows.last().copy(amount = "") else rows)
    }

    /** The entry's date moved: a line cannot post before it, and one on the same day says nothing. */
    fun dated(day: String): EntryCard {
        fun moved(rows: List<CardRow>) = rows.map { if (it.postsOn != null && it.postsOn <= day) it.copy(postsOn = null) else it }
        return copy(from = moved(from), to = moved(to))
    }
}

/** A shared bill's split as the server works it out; empty until it has. */
data class BillShare(val mine: String = "", val owed: String = "")

/** Whether the entry takes money out of the budget or brings it in. */
enum class Way { OUT, INTO }

/** A row as it is drawn: a chosen one, or the open one still to be chosen ([choice] null). */
data class LaidRow(
    val id: String,
    val choice: String?,
    /** What it comes to, or "" while that is not known. */
    val value: String,
    /** Whether it takes what the others leave. */
    val rest: Boolean,
    val postsOn: String?,
)

data class CardLayout(
    val rows: Map<Part, List<LaidRow>>,
    /** What each part adds up to ("" while it is not known). */
    val whole: Map<Part, String>,
    val way: Way?,
    /** With a person on it, an entry's envelopes are chosen on its own page. */
    val person: Boolean,
    /** Whether nothing of a shared bill is yours (the others owe all of it): there is nothing to sort. */
    val theirs: Boolean = false,
) {
    /** How much the rows of a part take beyond what there is, or null. */
    fun over(part: Part): String? {
        val whole = figure(whole[part])
        val more = rows.getValue(part).fold(BigDecimal.ZERO) { sum, row -> sum + figure(row.value) } - whole
        return if (more.signum() > 0 && whole.signum() > 0) plain(more) else null
    }

    /** How many rows the card shows. */
    val count: Int get() = rows.filterKeys { it != Part.ENVELOPES || way != null }.values.sumOf { it.size }
}

private const val OPEN_ROW = "open"

private fun figure(text: String?): BigDecimal = text?.toBigDecimalOrNull() ?: BigDecimal.ZERO

private fun plain(value: BigDecimal): String = if (value.signum() == 0) "0" else value.stripTrailingZeros().toPlainString()

/** An amount as the keypad would have typed it: "120.00000000" is "120". */
fun typedAmount(value: String?): String = cleanAmount(value.orEmpty(), 2).removeSuffix(".00")

/** The rows an entry starts with. What no picker offers is not chosen (a line on plain Expenses waits for its category).
 * Several rows keep their amounts, the last following the total when together they are all of [whole]. */
fun startRows(rows: List<FormRow>, whole: String? = null, offers: (String) -> Boolean): List<CardRow> {
    val chosen = rows.filter { it.choice != null && offers(it.choice) }
    val sum = chosen.fold(BigDecimal.ZERO) { all, row -> all + figure(row.amount) }
    val all = if (whole == null) chosen.size == rows.size else figure(whole).compareTo(sum) == 0
    return chosen.mapIndexed { index, row ->
        CardRow(row.choice.orEmpty(), if (all && index == chosen.lastIndex) "" else typedAmount(row.amount), row.postedOn)
    }
}

private fun laid(rows: List<CardRow>, whole: String): List<LaidRow> {
    val rest = rows.fold(figure(whole)) { left, row -> left - figure(row.amount) }
    val left = if (rest.signum() > 0) plain(rest) else ""
    val last = rows.indexOfLast { it.amount.isEmpty() }
    val out = rows.mapIndexed { index, row ->
        LaidRow(row.id, row.choice, row.amount.ifEmpty { if (index == last) left else "" }, index == last, row.postsOn)
    }
    return if (last < 0 && (rows.isEmpty() || rest.signum() > 0)) out + LaidRow(OPEN_ROW, null, left, true, null) else out
}

/** The card worked out: the rows with their amounts, and how much of the entry its envelopes can cover, which is only
 * what left Cash and Credit (or came back to them), and only the person's own share of a shared bill ([bill]). */
fun layOut(card: EntryCard, groups: List<PickGroup>, bill: BillShare? = null): CardLayout {
    val category = categoryPart(card.kind)
    fun whole(part: Part) = if (part == category) bill?.mine ?: card.total else card.total
    val from = laid(card.from, whole(Part.FROM))
    val to = laid(card.to, whole(Part.TO))
    val person = (card.from + card.to).any { groupOf(it.choice, groups) == "People" }
    fun budget(rows: List<LaidRow>) = rows.filter { groupOf(it.choice, groups) in BUDGET_GROUPS }
    fun sum(rows: List<LaidRow>) = rows.fold(BigDecimal.ZERO) { all, row -> all + figure(row.value) }
    val gave = budget(from)
    val given = budget(to)

    var way: Way? = null
    var covers = ""
    val transfer = card.kind == Kind.TRANSFER
    val account = if (card.kind == Kind.EXPENSE) card.from else card.to
    if (person || (transfer && (card.from.isEmpty() || card.to.isEmpty()))) {
        way = null
    } else if (!transfer && account.isEmpty()) {
        // No account yet: most entries are paid from the budget, so the row is there from the start.
        way = if (card.kind == Kind.EXPENSE) Way.OUT else Way.INTO
        covers = bill?.mine ?: card.total
    } else if (figure(card.total).signum() > 0 && bill?.mine != "") {
        val crossed = sum(gave) - sum(given) - figure(bill?.owed)
        way = if (crossed.signum() > 0) Way.OUT else if (crossed.signum() < 0) Way.INTO else null
        covers = if (way == null) "" else plain(crossed.abs())
    } else if (gave.isEmpty() != given.isEmpty()) {
        way = if (gave.isEmpty()) Way.INTO else Way.OUT
    }
    return CardLayout(
        rows = mapOf(Part.FROM to from, Part.TO to to, Part.ENVELOPES to laid(card.envelopes, covers)),
        whole = mapOf(Part.FROM to whole(Part.FROM), Part.TO to whole(Part.TO), Part.ENVELOPES to covers),
        way = way,
        person = person,
        theirs = bill != null && bill.mine.isNotEmpty() && figure(bill.mine).signum() == 0,
    )
}

/** The parts the card shows, in order: the account first, then what it was for, then the envelopes. */
fun partsShown(kind: Kind, card: CardLayout): List<Part> {
    val category = categoryPart(kind)
    val sides = if (category == Part.FROM) listOf(Part.TO, Part.FROM) else listOf(Part.FROM, Part.TO)
    return sides.filterNot { card.theirs && it == category } + if (card.way == null) emptyList() else listOf(Part.ENVELOPES)
}

/** An entry ready to be sent, or what is missing. */
sealed interface Draft {
    /** [envelopes] null: nothing is said of them (an entry with a person). */
    data class Ready(val rows: List<EntryRow>, val envelopes: List<EnvelopePartBody>?) : Draft
    data class Missing(val what: String) : Draft
}

fun draft(card: EntryCard, laid: CardLayout, groups: List<PickGroup>, envelopes: List<PickOption>): Draft {
    if (figure(card.total).signum() <= 0) return Draft.Missing("Enter an amount")
    val rows = mutableListOf<EntryRow>()
    val category = categoryPart(card.kind)
    for (part in listOf(Part.FROM, Part.TO)) {
        if (part == category && laid.theirs) continue
        for (row in laid.rows.getValue(part)) {
            if (row.choice == null && part != category) {
                return Draft.Missing(
                    when (card.kind) {
                        Kind.EXPENSE -> "Choose where it was paid from"
                        Kind.INCOME -> "Choose where it was paid into"
                        Kind.TRANSFER -> "Choose both accounts"
                    },
                )
            }
            if (row.value.isEmpty()) return Draft.Missing("Enter an amount for ${optionOf(row.choice, groups)?.label ?: "each row"}, or take it off")
            // A category left out is saved as Uncategorised and waits in To sort.
            rows += EntryRow(
                row.choice,
                if (part == Part.FROM) "credit" else "debit",
                row.value,
                postedOn = if (part == category) null else row.postsOn,
            )
        }
        laid.over(part)?.let { return Draft.Missing("The rows add up to $it more than the amount") }
    }
    val ids = rows.mapNotNull { it.choice }
    if (ids.toSet().size != ids.size) return Draft.Missing("Choose two different accounts")
    if (laid.person) return Draft.Ready(rows, null)
    val parts = mutableListOf<EnvelopePartBody>()
    for (row in if (laid.way == null) emptyList() else laid.rows.getValue(Part.ENVELOPES)) {
        val choice = row.choice ?: continue
        if (row.value.isEmpty()) {
            return Draft.Missing("Enter an amount for ${envelopes.firstOrNull { it.id == choice }?.label ?: "each envelope"}, or take it off")
        }
        parts += EnvelopePartBody(choice, row.value)
    }
    laid.over(Part.ENVELOPES)?.let { return Draft.Missing("The envelopes take $it more than what leaves the budget") }
    return Draft.Ready(rows, parts)
}

/** What an envelope holds: how much, and whether it is short. */
data class Holds(val amount: String, val short: Boolean)

/** What an envelope holds once this entry took [amount] from it (or gave it [back]). */
fun envelopeAfter(balance: String?, amount: String, back: Boolean = false): Holds {
    val after = if (back) figure(balance) + figure(amount) else figure(balance) - figure(amount)
    return Holds(plain(after.abs()), after.signum() < 0)
}
