package app.finode.entry

import app.finode.data.api.PickGroup
import app.finode.data.api.PickOption
import app.finode.data.api.UsualAccounts

// What each kind of entry offers on each side, and what the sides are called.

enum class Kind(val key: String, val label: String) {
    EXPENSE("expense", "Expense"),
    INCOME("income", "Income"),
    TRANSFER("transfer", "Transfer"),
}

/** The pickers' headings (services/pages/pickers.py): the budget's account types, the ones outside it, and the categories. */
val BUDGET_GROUPS = listOf("Cash", "Credit")
val OUTSIDE_GROUPS = listOf("Reserve", "Loan")
private val ACCOUNT_GROUPS = BUDGET_GROUPS + OUTSIDE_GROUPS
// A transfer can also go to or come from a contact: lending to them, borrowing from them.
private val TRANSFER_GROUPS = ACCOUNT_GROUPS + "Contacts"
const val SPENDING = "Expenses"
const val EARNING = "Income"

data class SideSpec(val title: String, val groups: List<String>)

/** An expense or an income may touch only a Reserve or a Loan (interest): it takes a category like any other. */
fun side(kind: Kind, part: Part): SideSpec = when (part) {
    Part.ENVELOPES -> SideSpec("Envelope", emptyList())
    Part.FROM -> when (kind) {
        Kind.EXPENSE -> SideSpec("From", ACCOUNT_GROUPS)
        Kind.INCOME -> SideSpec("Category", listOf(EARNING))
        Kind.TRANSFER -> SideSpec("From", TRANSFER_GROUPS)
    }
    Part.TO -> when (kind) {
        Kind.EXPENSE -> SideSpec("Category", listOf(SPENDING))
        Kind.INCOME -> SideSpec("Into", ACCOUNT_GROUPS)
        Kind.TRANSFER -> SideSpec("To", TRANSFER_GROUPS)
    }
}

/** The side that says what an expense or an income was for; a transfer has none. */
fun categoryPart(kind: Kind): Part? = when (kind) {
    Kind.EXPENSE -> Part.TO
    Kind.INCOME -> Part.FROM
    Kind.TRANSFER -> null
}

fun offered(spec: SideSpec, groups: List<PickGroup>): List<PickGroup> = groups.filter { it.title in spec.groups }

fun groupOf(id: String?, groups: List<PickGroup>): String? =
    if (id == null) null else groups.firstOrNull { g -> g.options.any { it.id == id } }?.title

fun optionOf(id: String?, groups: List<PickGroup>): PickOption? =
    if (id == null) null else groups.firstNotNullOfOrNull { g -> g.options.firstOrNull { it.id == id } }

private const val USUAL_SHOWN = 3

/** The accounts a side offers in one tap: the ones usually picked there, without what the entry already has ([used]). */
fun usualOn(kind: Kind, part: Part, usual: UsualAccounts, used: List<String?>, groups: List<PickGroup>): List<PickOption> = when (kind) {
    Kind.EXPENSE -> usual.expense
    Kind.INCOME -> usual.income
    Kind.TRANSFER -> if (part == Part.FROM) usual.transferFrom else usual.transferTo
}.filter { it !in used }.mapNotNull { optionOf(it, groups) }.take(USUAL_SHOWN)
