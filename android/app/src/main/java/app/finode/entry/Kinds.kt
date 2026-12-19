package app.finode.entry

import app.finode.api.EntryRow
import app.finode.api.PickGroup
import app.finode.api.PickOption

// What each kind of entry offers on each side, and which lines carry a category. The server holds the same rules
// (TransactionService._check_crossing, services/entry.check_blank) and refuses anything else; this only keeps the
// screen from offering what it would refuse.

enum class Kind(val key: String, val label: String) {
    EXPENSE("expense", "Expense"),
    INCOME("income", "Income"),
    TRANSFER("transfer", "Transfer"),
}

/** The pickers' headings (services/pickers.py): the budget's account types, the ones outside it, and the categories. */
val BUDGET_GROUPS = listOf("Cash", "Credit")
val OUTSIDE_GROUPS = listOf("Reserve", "Loan")
private val ACCOUNT_GROUPS = BUDGET_GROUPS + OUTSIDE_GROUPS
// A transfer can also go to or come from a person: lending to them, borrowing from them.
private val TRANSFER_GROUPS = ACCOUNT_GROUPS + "People"
const val SPENDING = "Expenses"
const val EARNING = "Income"

data class SideSpec(val title: String, val groups: List<String>)

fun fromSide(kind: Kind) = when (kind) {
    Kind.EXPENSE -> SideSpec("Paid from", ACCOUNT_GROUPS)
    Kind.INCOME -> SideSpec("Earned from", listOf(EARNING))
    Kind.TRANSFER -> SideSpec("From", TRANSFER_GROUPS)
}

fun toSide(kind: Kind) = when (kind) {
    Kind.EXPENSE -> SideSpec("Spent on", listOf(SPENDING))
    Kind.INCOME -> SideSpec("Paid into", ACCOUNT_GROUPS)
    Kind.TRANSFER -> SideSpec("To", TRANSFER_GROUPS)
}

fun offered(spec: SideSpec, groups: List<PickGroup>): List<PickGroup> = groups.filter { it.title in spec.groups }

fun groupOf(id: String?, groups: List<PickGroup>): String? =
    groups.firstOrNull { g -> g.options.any { it.id == id } }?.title

fun optionOf(id: String?, groups: List<PickGroup>): PickOption? =
    groups.firstNotNullOfOrNull { g -> g.options.firstOrNull { it.id == id } }

/** An expense paid from a Reserve or a Loan, or income paid into one, stays outside the budget (interest added to a
 * loan, interest earned on a fund): it takes no category at all. */
fun noCategory(kind: Kind, account: String?, groups: List<PickGroup>): Boolean =
    kind != Kind.TRANSFER && groupOf(account, groups) in OUTSIDE_GROUPS

/** A transfer between the budget and a Reserve or a Loan crosses the budget's edge, so the outside line says what it
 * was for: a spending category going out (SIP, EMI), an earning one coming back (Redeemed, Borrowed). Null when no
 * category is asked for; else the group it is picked from. */
fun crossingCategoryGroup(
    kind: Kind,
    from: String?,
    to: String?,
    groups: List<PickGroup>,
    outsidePeople: Boolean = false,
): String? {
    if (kind != Kind.TRANSFER) return null
    // Money lent to or borrowed from a person outside the budget (their Outside account): the person counts as outside.
    val outside = if (outsidePeople) OUTSIDE_GROUPS + "People" else OUTSIDE_GROUPS
    val a = groupOf(from, groups)
    val b = groupOf(to, groups)
    return when {
        a in BUDGET_GROUPS && b in outside -> SPENDING
        a in outside && b in BUDGET_GROUPS -> EARNING
        else -> null
    }
}

/** Whether a transfer is with a person, so it can be kept inside the budget or outside it. */
fun withPerson(kind: Kind, from: String?, to: String?, groups: List<PickGroup>): Boolean =
    kind == Kind.TRANSFER && (groupOf(from, groups) == "People" || groupOf(to, groups) == "People")

/** What the person chose, as /api/entries rows (a credit and a debit of the same amount), or why it can't be saved. */
sealed interface Draft {
    data class Ready(val rows: List<EntryRow>) : Draft
    data class Missing(val what: String) : Draft
}

fun draft(
    kind: Kind,
    amount: String,
    from: String?,
    to: String?,
    category: String?,
    groups: List<PickGroup>,
    outsidePeople: Boolean = false,
    // The Add page asks no category (2026-12-15): money over the budget's edge then waits on Envelopes; a person's loan
    // kept outside the budget still names one.
    askCrossing: Boolean = true,
): Draft {
    if (amount.isEmpty() || amount.all { it == '0' || it == '.' }) return Draft.Missing("Enter an amount")
    return when (kind) {
        Kind.EXPENSE -> {
            if (from == null) return Draft.Missing("Choose where it was paid from")
            // The category is optional (2026-12-13): left out, the entry waits as Uncategorised and is filed from Envelopes.
            val bare = noCategory(kind, from, groups)
            Draft.Ready(listOf(EntryRow(from, "credit", amount), EntryRow(if (bare) null else to, "debit", amount)))
        }
        Kind.INCOME -> {
            if (to == null) return Draft.Missing("Choose where it was paid into")
            val bare = noCategory(kind, to, groups)
            Draft.Ready(listOf(EntryRow(if (bare) null else from, "credit", amount), EntryRow(to, "debit", amount)))
        }
        Kind.TRANSFER -> {
            if (from == null || to == null) return Draft.Missing("Choose both accounts")
            if (from == to) return Draft.Missing("Choose two different accounts")
            val crossing = crossingCategoryGroup(kind, from, to, groups, outsidePeople)
            if (crossing != null && category == null && (askCrossing || outsidePeople)) return Draft.Missing("Say what it was for")
            val outsideFrom = crossing == EARNING
            Draft.Ready(
                listOf(
                    EntryRow(from, "credit", amount, categoryId = if (outsideFrom) category else null),
                    EntryRow(to, "debit", amount, categoryId = if (crossing == SPENDING) category else null),
                ),
            )
        }
    }
}

/** The rows with [account]'s line posted on [day] instead of the entry's own [date] (a card that posts later). */
fun withPostingDay(rows: List<EntryRow>, account: String?, day: String?, date: String): List<EntryRow> {
    if (account == null || day == null || day == date) return rows
    return rows.map { if (it.choice == account) it.copy(postedOn = day) else it }
}
