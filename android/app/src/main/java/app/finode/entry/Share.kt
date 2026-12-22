package app.finode.entry

import app.finode.api.EntryRow
import app.finode.api.Share
import app.finode.api.SharePerson
import app.finode.api.SharedPerson
import app.finode.api.SharedWith
import app.finode.money.Sign
import app.finode.money.shortDate
import app.finode.money.signOf

// A bill or an income shared with people, as the Add screen builds it. The server works out every share and what is
// owed; this only says what is still missing before it is asked. A bill is always one you paid (2026-12-22): who else
// paid is not asked, and its account is the page's own "Paid from".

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
    val people: List<String> = emptyList(),
    val values: Map<String, String> = emptyMap(),
    val mine: String = "",
) {
    /** Another way to split: what was typed means something else now (₹300 is not 300%). */
    fun using(next: Method): BillSplit = if (next == method) this else BillSplit(next, people)

    fun toggled(person: String): BillSplit =
        if (person in people) copy(people = people - person, values = values - person) else copy(people = people + person)

    /** What was typed for a person, or for you ([who] null). */
    fun valueOf(who: String?): String = if (who == null) mine else values[who].orEmpty()

    fun withValue(who: String?, value: String): BillSplit = if (who == null) copy(mine = value) else copy(values = values + (who to value))
}

private fun nothing(amount: String): Boolean = amount.all { it == '0' || it == '.' }

fun billShare(amount: String, split: BillSplit): ShareDraft {
    if (nothing(amount)) return ShareDraft.Missing("Enter an amount")
    if (split.people.isEmpty()) return ShareDraft.Missing("Choose who shares it")
    if (split.method == Method.EQUAL) {
        return ShareDraft.Ready(Share("expense", method = split.method.key, people = split.people.map { SharePerson(it) }))
    }
    if (split.mine.isEmpty()) return ShareDraft.Missing("Give your own share")
    if (split.people.any { split.valueOf(it).isEmpty() }) return ShareDraft.Missing("Give everyone a share")
    return ShareDraft.Ready(
        Share("expense", method = split.method.key, selfValue = split.mine, people = split.people.map { SharePerson(it, value = split.valueOf(it)) }),
    )
}

/** The accounts a shared bill was paid from, as its rows: one, or several with the last taking the rest. */
fun paidFrom(amount: String, account: String?, several: List<AccountShare>, names: (String) -> String): Draft {
    if (several.size > 1) {
        return when (val d = severalDraft(amount, "credit", several, null, names)) {
            is Draft.Missing -> d
            is Draft.Ready -> Draft.Ready(d.rows.filter { it.side == "credit" })
        }
    }
    if (account == null) return Draft.Missing("Choose where it was paid from")
    return Draft.Ready(listOf(EntryRow(account, "credit", amount)))
}

/** An income: [from] is the earning category, [to] the account it was paid into, [values] each person's part of it, and
 * [received] what each of them received of it for you. */
fun incomeShare(
    amount: String,
    from: String?,
    to: String?,
    people: List<String>,
    values: Map<String, String>,
    received: Map<String, String> = emptyMap(),
): ShareDraft {
    if (nothing(amount)) return ShareDraft.Missing("Enter an amount")
    if (from == null) return ShareDraft.Missing("Choose where it was earned from")
    if (to == null) return ShareDraft.Missing("Choose where it was paid into")
    if (people.isEmpty()) return ShareDraft.Missing("Choose who shares it")
    if (people.any { values[it].isNullOrEmpty() }) return ShareDraft.Missing("Say each person's part")
    return ShareDraft.Ready(
        Share(
            "income",
            categoryId = from,
            accountId = to,
            people = people.map { id -> SharePerson(id, theirs = values.getValue(id), received = received[id]?.takeIf { it.isNotEmpty() }) },
        ),
    )
}

/** "Asha", "Asha and Ravi", "Asha, Ravi and Meera". */
fun namesOf(names: List<String>): String =
    if (names.size < 2) names.firstOrNull().orEmpty() else names.dropLast(1).joinToString(", ") + " and " + names.last()

/** "Your share is ₹1,000. Asha still owes you ₹1,000." */
fun stillOwed(shared: SharedWith, money: (String) -> String): String {
    val owing = shared.people.filter { it.direction == "receivable" && signOf(it.outstanding) != Sign.NONE }
    val yours = "Your share is ${money(shared.yourShare)}."
    if (owing.isEmpty()) return yours
    val who = if (owing.size == 1) "${owing.first().name} still owes" else "${owing.size} people still owe"
    return "$yours $who you ${money(shared.stillOwed)}."
}

/** Where a person on a bill stands: "Owes you", "Paid you back · 24 Dec". A bill recorded before 2026-12-22 may be one
 * they paid part of: then you owe them. */
fun standing(p: SharedPerson, today: String, money: (String) -> String): String {
    val payable = p.direction == "payable"
    if (signOf(p.outstanding) != Sign.NONE) {
        val word = if (payable) "You owe them" else "Owes you"
        return if (money(p.outstanding) == money(p.share)) word else "$word ${money(p.outstanding)}"
    }
    val day = p.settledOn ?: return "Nothing owed"
    return (if (payable) "You paid them back · " else "Paid you back · ") + shortDate(day, today)
}
