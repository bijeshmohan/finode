package app.finode.entry

import app.finode.data.api.EntryFormView
import app.finode.data.api.FormRow

// Where the Add screen starts: from what the server (or the phone's own books) says an entry is. An expense, an income
// or a transfer is changed here whatever it is split into; a bill shared with people, an entry a person's page looks
// after and a general entry are changed where they can be shown whole.

sealed interface EditStart {
    data class Ready(val card: EntryCard) : EditStart

    /** Why this entry is not edited here: `person` (their page looks after it), `shared` or `other`. */
    data class Elsewhere(val why: String) : EditStart
}

private fun kindOf(form: EntryFormView): Kind? = Kind.entries.firstOrNull { it.key == form.kind }

fun editStart(form: EntryFormView): EditStart = when {
    form.personPage != null -> EditStart.Elsewhere("person")
    form.mode == "split" -> EditStart.Elsewhere("shared")
    kindOf(form) == null -> EditStart.Elsewhere("other")
    else -> EditStart.Ready(started(form))
}

/** The form's rows and envelopes as the card shows them. An unknown kind (every account offered, on the web) is an
 * expense. */
fun started(form: EntryFormView): EntryCard {
    val known = form.groups.flatMapTo(mutableSetOf()) { g -> g.options.map { it.id } }
    fun side(rows: List<FormRow>) = startRows(rows) { it in known }.map { if (it.postsOn == form.date) it.copy(postsOn = null) else it }
    val card = EntryCard(
        kind = kindOf(form) ?: Kind.EXPENSE,
        total = typedAmount(form.total ?: form.fromRows.firstOrNull()?.amount ?: form.toRows.firstOrNull()?.amount),
        from = side(form.fromRows),
        to = side(form.toRows),
    )
    // The envelopes may cover only some of what they could: they start against all of it.
    val covers = layOut(card, form.groups).whole.getValue(Part.ENVELOPES)
    val envelopes = form.envelopes.mapTo(mutableSetOf()) { it.id }
    return card.copy(envelopes = startRows(form.envelopeRows.map { FormRow(it.envelopeId, it.amount) }, covers) { it in envelopes })
}
