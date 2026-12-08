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
        return EditStart.Ready(kind, amount, from[0].choice, to[0].choice, from[0].categoryId ?: to[0].categoryId, null)
    }
    if (kind == Kind.EXPENSE && from.size == 1 && to.size >= 2) {
        val amount = amountOf(form.total ?: from[0].amount)
        return EditStart.Ready(kind, amount, from[0].choice, null, null, to.map { SplitLine(it.choice, amountOf(it.amount)) })
    }
    return EditStart.Elsewhere("other")
}
