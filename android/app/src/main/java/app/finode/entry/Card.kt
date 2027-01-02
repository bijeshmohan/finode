package app.finode.entry

import app.finode.data.api.EntryRow
import app.finode.data.api.EnvelopePartBody
import app.finode.data.api.FormRow
import app.finode.data.api.PickGroup
import app.finode.data.api.PickOption
import app.finode.money.cleanAmount
import java.math.BigDecimal
import java.math.RoundingMode
import java.util.UUID
import kotlinx.serialization.Serializable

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
    /** What a part's amounts were typed for, where that was one's own share of a bill; else they were for the whole entry.
     * A bill shared (or no longer) after its rows were filled in shows them scaled from it, and keeps what was typed, so
     * that taking the contacts off brings it back. */
    val typedFor: Map<Part, String> = emptyMap(),
    /** How many decimals the currency has. */
    val places: Int = 2,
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

    /** Another kind: what it does not offer is unchosen, and the envelopes with it (the money goes another way). Between
     * an expense and an income the account goes along: it was paid from, and is now paid into. So does a transfer's, where
     * the new kind has it on the other side and that side is empty. */
    fun turned(next: Kind, groups: List<PickGroup>): EntryCard {
        if (next == kind) return this
        if (kind == Kind.EXPENSE && next == Kind.INCOME) return copy(kind = next, from = emptyList(), to = from, envelopes = emptyList(), typedFor = emptyMap())
        if (kind == Kind.INCOME && next == Kind.EXPENSE) return copy(kind = next, from = to, to = emptyList(), envelopes = emptyList(), typedFor = emptyMap())
        fun kept(part: Part): List<CardRow> {
            val options = offered(side(next, part), groups).flatMapTo(mutableSetOf()) { g -> g.options.map { it.id } }
            val own = this[part].filter { it.choice in options }
            if (own.isNotEmpty() || next == Kind.TRANSFER || part == categoryPart(next)) return own
            return this[if (part == Part.FROM) Part.TO else Part.FROM].filter { it.choice in options }
        }
        return copy(kind = next, from = kept(Part.FROM), to = kept(Part.TO), envelopes = emptyList(), typedFor = emptyMap())
    }

    /** A part about to be changed: its amounts become the ones drawn, and are from then on typed for that. */
    fun asDrawn(part: Part, laid: CardLayout): EntryCard {
        val shown = if (part in laid.scaled) laid.rows.getValue(part).associate { it.id to it.value } else emptyMap()
        val rows = this[part].map { if (it.amount.isEmpty()) it else it.copy(amount = shown[it.id] ?: it.amount) }
        val types = laid.typesFor[part]
        return with(part, rows).copy(typedFor = if (types == null) typedFor - part else if (types.isEmpty()) typedFor else typedFor + (part to types))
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
    /** With a person on it, an entry says whether it is kept inside the budget, and its envelopes only where it is not. */
    val contact: Boolean,
    /** Money with a contact kept outside the budget: what leaves (or comes into) Cash and Credit has envelopes. */
    val outside: Boolean = false,
    /** Whether nothing of a shared bill is yours (the others owe all of it): there is nothing to sort. */
    val theirs: Boolean = false,
    /** The parts whose amounts are what was typed, scaled to another total. */
    val scaled: Set<Part> = emptySet(),
    /** What an amount typed now is for, where that is one's own share of a bill ("" while it is not known). */
    val typesFor: Map<Part, String> = emptyMap(),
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
fun typedAmount(value: String?, places: Int): String =
    cleanAmount(value.orEmpty(), places).let { if (it.substringAfter('.', "").all { digit -> digit == '0' }) it.substringBefore('.') else it }

/** The rows an entry starts with. What no picker offers is not chosen (a line on plain Expenses waits for its category).
 * Several rows keep their amounts, the last following the total when together they are all of [whole]. */
fun startRows(rows: List<FormRow>, places: Int, whole: String? = null, offers: (String) -> Boolean): List<CardRow> {
    val chosen = rows.filter { it.choice != null && offers(it.choice) }
    val sum = chosen.fold(BigDecimal.ZERO) { all, row -> all + figure(row.amount) }
    val all = if (whole == null) chosen.size == rows.size else figure(whole).compareTo(sum) == 0
    return chosen.mapIndexed { index, row ->
        CardRow(row.choice.orEmpty(), if (all && index == chosen.lastIndex) "" else typedAmount(row.amount, places), row.postedOn)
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

/** [rows] typed for [from], in the same proportions for [to]. Amounts that were all of it are all of it again: the last
 * takes what rounding leaves. */
private fun scaled(rows: List<CardRow>, from: BigDecimal, to: BigDecimal, places: Int): List<CardRow> {
    val parts = rows.map { if (it.amount.isEmpty()) null else (figure(it.amount) * to).divide(from, places, RoundingMode.HALF_UP) }.toMutableList()
    val last = parts.indexOfLast { it != null }
    if (rows.fold(BigDecimal.ZERO) { all, row -> all + figure(row.amount) }.compareTo(from) == 0) {
        parts[last] = parts.filterIndexed { i, _ -> i != last }.fold(to) { left, part -> left - (part ?: BigDecimal.ZERO) }
    }
    return rows.zip(parts) { row, part -> if (part == null) row else row.copy(amount = typedAmount(part.setScale(places, RoundingMode.HALF_UP).toPlainString(), places)) }
}

/** The card worked out: the rows with their amounts, and how much of the entry its envelopes can cover, which is only
 * what left Cash and Credit (or came back to them), and only the person's own share of a shared bill ([bill]). [outside]: money with a contact is kept outside
 * the budget. */
fun layOut(card: EntryCard, groups: List<PickGroup>, bill: BillShare? = null, outside: Boolean = false): CardLayout {
    val category = categoryPart(card.kind)
    fun whole(part: Part) = if (part == category) bill?.mine ?: card.total else card.total
    val moved = mutableSetOf<Part>()
    // [entire]: what the part adds up to when nobody shares the entry.
    fun rows(part: Part, whole: String, entire: String): List<LaidRow> {
        val base = figure(card.typedFor[part] ?: entire)
        val now = figure(whole)
        val same = base.compareTo(now) == 0 || base.signum() <= 0 || now.signum() <= 0
        if (same || card[part].all { it.amount.isEmpty() }) return laid(card[part], whole)
        moved += part
        return laid(scaled(card[part], base, now, card.places), whole)
    }
    fun side(part: Part) = if (part == category) rows(part, whole(part), card.total) else laid(card[part], card.total)
    val from = side(Part.FROM)
    val to = side(Part.TO)
    val contact = (card.from + card.to).any { groupOf(it.choice, groups) == "Contacts" }
    fun budget(rows: List<LaidRow>) = rows.filter { groupOf(it.choice, groups) in BUDGET_GROUPS }
    fun sum(rows: List<LaidRow>) = rows.fold(BigDecimal.ZERO) { all, row -> all + figure(row.value) }
    val gave = budget(from)
    val given = budget(to)

    var way: Way? = null
    var covers = ""
    var entire = ""
    val transfer = card.kind == Kind.TRANSFER
    val account = if (card.kind == Kind.EXPENSE) card.from else card.to
    val apart = contact && outside && transfer
    val unpaired = transfer && (card.from.isEmpty() || card.to.isEmpty())
    if (apart && unpaired) {
        // No account of one's own yet: most money lent or borrowed is from the budget or into it.
        way = if (card.to.isEmpty()) Way.INTO else Way.OUT
        covers = card.total
        entire = card.total
    } else if ((contact && !apart) || unpaired) {
        way = null
    } else if (!transfer && account.isEmpty()) {
        // No account yet: most entries are paid from the budget, so the row is there from the start.
        way = if (card.kind == Kind.EXPENSE) Way.OUT else Way.INTO
        covers = bill?.mine ?: card.total
        entire = card.total
    } else if (figure(card.total).signum() > 0 && bill?.mine != "") {
        val all = sum(gave) - sum(given)
        val crossed = all - figure(bill?.owed)
        entire = plain(all.abs())
        way = if (crossed.signum() > 0) Way.OUT else if (crossed.signum() < 0) Way.INTO else null
        covers = if (way == null) "" else plain(crossed.abs())
    } else if (gave.isEmpty() != given.isEmpty()) {
        way = if (gave.isEmpty()) Way.INTO else Way.OUT
    }
    val paid = rows(Part.ENVELOPES, covers, entire)
    return CardLayout(
        rows = mapOf(Part.FROM to from, Part.TO to to, Part.ENVELOPES to paid),
        whole = mapOf(Part.FROM to whole(Part.FROM), Part.TO to whole(Part.TO), Part.ENVELOPES to covers),
        way = way,
        contact = contact,
        outside = apart,
        theirs = bill != null && bill.mine.isNotEmpty() && figure(bill.mine).signum() == 0,
        scaled = moved,
        typesFor = if (bill == null || category == null) emptyMap() else mapOf(category to bill.mine, Part.ENVELOPES to covers),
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
    /** [envelopes] null: nothing is said of them (money with a contact inside the budget). */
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
    if (laid.contact && !laid.outside) return Draft.Ready(rows, null)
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
