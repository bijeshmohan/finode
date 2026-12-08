package app.finode.entry

import app.finode.api.EntryFormView
import app.finode.money.cleanAmount

// Editing an entry starts the Add screen from what the server says the entry is. The app edits the shapes it can
// show: one line each way, or an expense split across categories. Anything else (a bill shared with people, an entry
// a person's page looks after, a general entry) is edited where it can be shown whole.

sealed interface EditStart {
    data class Ready(
        val kind: Kind,
        val amount: String,
        val from: String?,
        val to: String?,
        val category: String?,
        val lines: List<SplitLine>?,
        // The day the account posts it, when not the entry's own (a card that posts a day or two later).
        val postedOn: String? = null,
    ) : EditStart

    /** Why this entry is not edited here: `person` (their page looks after it), `shared` or `other`. */
    data class Elsewhere(val why: String) : EditStart
}

private fun amountOf(value: String?): String = cleanAmount(value ?: "", 2)

fun editStart(form: EntryFormView): EditStart {
    if (form.personPage != null) return EditStart.Elsewhere("person")
    if (form.mode == "split") return EditStart.Elsewhere("shared")
    val kind = Kind.entries.firstOrNull { it.key == form.kind } ?: return EditStart.Elsewhere("other")
    val from = form.fromRows
    val to = form.toRows
    if (from.size == 1 && to.size == 1) {
        val amount = amountOf(form.total ?: from[0].amount ?: to[0].amount)
        val posted = if (kind == Kind.INCOME) to[0].postedOn else from[0].postedOn
        return EditStart.Ready(kind, amount, from[0].choice, to[0].choice, from[0].categoryId ?: to[0].categoryId, null, posted)
    }
    if (kind == Kind.EXPENSE && from.size == 1 && to.size >= 2) {
        val amount = amountOf(form.total ?: from[0].amount)
        return EditStart.Ready(kind, amount, from[0].choice, null, null, to.map { SplitLine(it.choice, amountOf(it.amount)) }, from[0].postedOn)
    }
    return EditStart.Elsewhere("other")
}

/** A new entry started from somewhere (Pay bill, an account's or a category's page): what it already says, or null
 * when it says nothing this screen shows (a blank form). */
fun newStart(form: EntryFormView): EditStart.Ready? {
    val kind = Kind.entries.firstOrNull { it.key == form.kind } ?: return null
    val from = form.fromRows.firstOrNull()
    val to = form.toRows.firstOrNull()
    if (from == null && to == null && form.total == null) return null
    val amount = amountOf(form.total ?: from?.amount ?: to?.amount)
    return EditStart.Ready(kind, amount, from?.choice, to?.choice, from?.categoryId ?: to?.categoryId, null)
}
