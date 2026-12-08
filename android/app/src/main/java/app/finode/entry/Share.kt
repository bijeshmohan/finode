package app.finode.entry

import app.finode.api.Share
import app.finode.api.SharePerson

// A bill or an income shared with people, as the Add screen's Share builds it. The server works out every share and
// what is owed; this only says what is still missing before it is asked.

/** How a bill is shared: equally, or by each one's amount, percentage or number of shares. */
enum class Method(val key: String, val label: String, val hint: String) {
    EQUAL("equal", "Equal", ""),
    EXACT("exact", "Amounts", "Each one's amount"),
    PERCENTAGE("percentage", "%", "Each one's percentage"),
    SHARES("shares", "Shares", "Each one's number of shares"),
}

sealed interface ShareDraft {
    data class Ready(val share: Share) : ShareDraft
    data class Missing(val what: String) : ShareDraft
}

/**
 * A bill: [from] is the account you paid from, [to] the spending category. An income: [from] is the earning category,
 * [to] the account it was paid into, and [values] each person's part of it. [mine] is your own share of a bill not
 * shared equally. [paid] is what each person paid of a bill or received of an income for you, and [selfPaid] what you
 * paid of a bill (blank: whatever the others did not).
 */
fun shareDraft(
    kind: Kind,
    amount: String,
    from: String?,
    to: String?,
    people: List<String>,
    method: Method,
    values: Map<String, String>,
    mine: String,
    paid: Map<String, String> = emptyMap(),
    selfPaid: String = "",
): ShareDraft {
    fun paidBy(id: String) = paid[id]?.takeIf { it.isNotEmpty() }
    val you = selfPaid.takeIf { it.isNotEmpty() }
    if (amount.isEmpty() || amount.all { it == '0' || it == '.' }) return ShareDraft.Missing("Enter an amount")
    return when (kind) {
        Kind.EXPENSE -> {
            if (from == null) return ShareDraft.Missing("Choose where it was paid from")
            if (to == null) return ShareDraft.Missing("Choose what it was spent on")
            if (people.isEmpty()) return ShareDraft.Missing("Choose who shares it")
            if (method == Method.EQUAL) {
                return ShareDraft.Ready(Share("expense", to, from, method.key, null, you, people.map { SharePerson(it, paid = paidBy(it)) }))
            }
            if (mine.isEmpty()) return ShareDraft.Missing("Give your own share")
            if (people.any { values[it].isNullOrEmpty() }) return ShareDraft.Missing("Give everyone a share")
            ShareDraft.Ready(
                Share("expense", to, from, method.key, mine, you, people.map { SharePerson(it, value = values.getValue(it), paid = paidBy(it)) }),
            )
        }
        Kind.INCOME -> {
            if (from == null) return ShareDraft.Missing("Choose where it was earned from")
            if (to == null) return ShareDraft.Missing("Choose where it was paid into")
            if (people.isEmpty()) return ShareDraft.Missing("Choose who shares it")
            if (people.any { values[it].isNullOrEmpty() }) return ShareDraft.Missing("Say each person's part")
            ShareDraft.Ready(
                Share("income", from, to, null, null, null, people.map { SharePerson(it, theirs = values.getValue(it), received = paidBy(it)) }),
            )
        }
        Kind.TRANSFER -> ShareDraft.Missing("A transfer is not shared")
    }
}
