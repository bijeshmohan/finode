package app.finode.entry

import app.finode.data.api.Share
import app.finode.data.api.ShareContact

// A bill or an income shared with contacts, as the Add screen builds it. The server works out every share and what is
// owed; this only says what is still missing before it is asked. A bill is always one you paid (2026-12-22): who else
// paid is not asked, and its accounts are the page's own.

/** How a bill is shared: equally, or by each one's amount, percentage or number of shares. */
enum class Method(val key: String, val label: String) {
    EQUAL("equal", "Equally"),
    EXACT("exact", "Amounts"),
    PERCENTAGE("percentage", "%"),
    SHARES("shares", "Shares"),
}

sealed interface ShareDraft {
    data class Ready(val share: Share) : ShareDraft
    data class Missing(val what: String) : ShareDraft
}

/**
 * Who shares a bill, and how: you are always in it. [values] is each one's amount, percentage or number of shares, and
 * [mine] your own; neither is asked when it is split equally.
 */
data class BillSplit(
    val method: Method = Method.EQUAL,
    val contacts: List<String> = emptyList(),
    val values: Map<String, String> = emptyMap(),
    val mine: String = "",
) {
    /** Another way to split: what was typed means something else now (₹300 is not 300%). */
    fun using(next: Method): BillSplit = if (next == method) this else BillSplit(next, contacts)

    fun toggled(contact: String): BillSplit =
        if (contact in contacts) copy(contacts = contacts - contact, values = values - contact) else copy(contacts = contacts + contact)

    /** What was typed for a contact, or for you ([who] null). */
    fun valueOf(who: String?): String = if (who == null) mine else values[who].orEmpty()

    fun withValue(who: String?, value: String): BillSplit = if (who == null) copy(mine = value) else copy(values = values + (who to value))
}

private fun nothing(amount: String): Boolean = amount.all { it == '0' || it == '.' }

fun billShare(amount: String, split: BillSplit): ShareDraft {
    if (nothing(amount)) return ShareDraft.Missing("Enter an amount")
    if (split.contacts.isEmpty()) return ShareDraft.Missing("Choose who shares it")
    if (split.method == Method.EQUAL) {
        return ShareDraft.Ready(Share("expense", method = split.method.key, contacts = split.contacts.map { ShareContact(it) }))
    }
    if (split.mine.isEmpty()) return ShareDraft.Missing("Give your own share")
    if (split.contacts.any { split.valueOf(it).isEmpty() }) return ShareDraft.Missing("Give everyone a share")
    return ShareDraft.Ready(
        Share("expense", method = split.method.key, selfValue = split.mine, contacts = split.contacts.map { ShareContact(it, value = split.valueOf(it)) }),
    )
}

/** An income: [from] is the earning category, [to] the account it was paid into, [values] each contact's part of it, and
 * [received] what each of them received of it for you. One who only received some of it has no part. */
fun incomeShare(
    amount: String,
    from: String?,
    to: String?,
    contacts: List<String>,
    values: Map<String, String>,
    received: Map<String, String> = emptyMap(),
): ShareDraft {
    if (nothing(amount)) return ShareDraft.Missing("Enter an amount")
    if (from == null) return ShareDraft.Missing("Choose where it was earned from")
    if (to == null) return ShareDraft.Missing("Choose where it was paid into")
    if (contacts.isEmpty()) return ShareDraft.Missing("Choose who shares it")
    if (contacts.any { values[it].isNullOrEmpty() && received[it].isNullOrEmpty() }) return ShareDraft.Missing("Say each contact's part")
    return ShareDraft.Ready(
        Share(
            "income",
            categoryId = from,
            accountId = to,
            contacts = contacts.map { id -> ShareContact(id, theirs = values[id]?.ifEmpty { null }, received = received[id]?.ifEmpty { null }) },
        ),
    )
}

/** "Asha", "Asha and Ravi", "Asha, Ravi and Meera". */
fun namesOf(names: List<String>): String =
    if (names.size < 2) names.firstOrNull().orEmpty() else names.dropLast(1).joinToString(", ") + " and " + names.last()
