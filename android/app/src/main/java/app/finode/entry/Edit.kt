package app.finode.entry

import app.finode.data.api.EntryFormView
import app.finode.data.api.FormRow
import java.math.BigDecimal

// Where the Add screen starts: from what the server (or the phone's own books) says an entry is. An expense, an income
// or a transfer is changed here whatever it is split into, shared with contacts or not; an entry a contact's page looks after
// and a general entry are changed where they can be shown whole.

sealed interface EditStart {
    data class Ready(val card: EntryCard) : EditStart

    /** Why this entry is not edited here: `contact` (their page looks after it) or `other`. */
    data class Elsewhere(val why: String) : EditStart
}

private fun kindOf(form: EntryFormView): Kind? = Kind.entries.firstOrNull { it.key == form.kind }

fun editStart(form: EntryFormView, places: Int = 2): EditStart = when {
    form.contactPage != null -> EditStart.Elsewhere("contact")
    kindOf(form) == null -> EditStart.Elsewhere("other")
    else -> EditStart.Ready(started(form, places))
}

/** An edited bill's own share, as its entry has it (its categories add up to it); the preview says it again. */
private fun billOf(form: EntryFormView): BillShare? {
    if (form.mode != "split" || form.kind != Kind.EXPENSE.key || form.total == null) return null
    val mine = form.toRows.fold(BigDecimal.ZERO) { sum, row -> sum + (row.amount?.toBigDecimalOrNull() ?: BigDecimal.ZERO) }
    return BillShare(mine.toPlainString(), (form.total.toBigDecimal() - mine).toPlainString())
}

/** What was typed for a share: an amount, a percentage or a number of shares, which may have more decimals than money. */
private fun typedShare(value: String?): String = value?.toBigDecimalOrNull()?.stripTrailingZeros()?.toPlainString().orEmpty()

/** Who shares a bill as the form has it. */
fun startBill(form: EntryFormView): BillSplit = with(form.expenseShare) {
    if (form.mode != "split" || form.kind != Kind.EXPENSE.key) return BillSplit()
    BillSplit(
        Method.entries.firstOrNull { it.key == method } ?: Method.EQUAL,
        contacts.map { it.contactId },
        contacts.filter { it.value != null }.associate { it.contactId to typedShare(it.value) },
        typedShare(selfValue),
    )
}

/** Whose parts of an income the form has, and what each received of it for you. */
class IncomeStart(val contacts: List<String>, val parts: Map<String, String>, val received: Map<String, String>)

fun startIncome(form: EntryFormView): IncomeStart {
    val contacts = if (form.mode == "split" && form.kind == Kind.INCOME.key) form.incomeShare.contacts else emptyList()
    return IncomeStart(
        contacts.map { it.contactId },
        contacts.associate { it.contactId to typedShare(it.theirs) },
        contacts.filter { it.received != null }.associate { it.contactId to typedShare(it.received) },
    )
}

/** The form's rows and envelopes as the card shows them. An unknown kind (every account offered, on the web) is an
 * expense. [places]: how many decimals the currency has. */
fun started(form: EntryFormView, places: Int = 2): EntryCard {
    val known = form.groups.flatMapTo(mutableSetOf()) { g -> g.options.map { it.id } }
    fun side(rows: List<FormRow>) = startRows(rows, places) { it in known }.map { if (it.postsOn == form.date) it.copy(postsOn = null) else it }
    // An income shared with contacts says where it came from and went apart from its rows.
    val income = form.incomeShare.takeIf { form.mode == "split" && form.kind == Kind.INCOME.key }
    val card = EntryCard(
        kind = kindOf(form) ?: Kind.EXPENSE,
        total = typedAmount(form.total ?: form.fromRows.firstOrNull()?.amount ?: form.toRows.firstOrNull()?.amount, places),
        from = side(income?.let { listOf(FormRow(it.categoryId)) } ?: form.fromRows),
        to = side(income?.let { listOf(FormRow(it.accountId)) } ?: form.toRows),
        places = places,
    )
    // The envelopes may cover only some of what they could: they start against all of it.
    val bill = billOf(form)
    val covers = layOut(card, form.groups, bill, form.outside).whole.getValue(Part.ENVELOPES)
    val envelopes = form.envelopes.mapTo(mutableSetOf()) { it.id }
    return card.copy(
        envelopes = startRows(form.envelopeRows.map { FormRow(it.envelopeId, it.amount) }, places, covers) { it in envelopes },
        // A shared bill's rows are of your own share already.
        typedFor = if (bill == null) emptyMap() else mapOf(Part.TO to bill.mine, Part.ENVELOPES to covers),
    )
}
