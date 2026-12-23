package app.finode.entry

import app.finode.api.DetailLine
import app.finode.api.SharedPerson
import app.finode.api.TransactionDetails
import app.finode.money.Sign
import app.finode.money.shortDate
import app.finode.money.signOf
import app.finode.money.signOfKind

// Everything about one entry on a single slip (2026-12-23, the owner's pick, direction A of project files
// transaction-page/): a group per fact with a quiet label at the left. What each row says is worked out here, as the
// web's Slip.tsx and iOS's Slip.swift do; ui/Slip.kt draws it.

/** What leads a row. */
sealed interface SlipMark {
    data class Tile(val icon: String, val tint: String? = null) : SlipMark

    /** An account's own icon, with no tile: blue inside the budget, grey outside it. */
    data class Account(val icon: String, val inBudget: Boolean) : SlipMark

    /** Every envelope has the same mark: which one it is, its name says (envelopes have no icons of their own). */
    data object Envelope : SlipMark

    /** Nothing chosen yet. */
    data class Missing(val envelope: Boolean) : SlipMark
}

/** Where a row leads. */
sealed interface SlipGoal {
    /** A page, by its route ("account/<id>"). */
    data class Page(val route: String) : SlipGoal
    data object SplitCategories : SlipGoal
    data object SplitEnvelopes : SlipGoal
}

data class SlipItem(
    val mark: SlipMark,
    val name: String,
    val sub: String? = null,
    /** Without its sign; null when it is simply the entry's whole amount. */
    val amount: String? = null,
    val sign: Sign = Sign.NONE,
    val goal: SlipGoal? = null,
)

data class SlipGroup(val label: String, val items: List<SlipItem>)

/** From this many rows the slip draws them closer together, so a long entry still fits the screen. */
const val LONG_SLIP = 13

private const val OPENING_ICON = "flag"
private const val PERSON_ICON = "user"

/** Where a person's share of a bill stands: "owes you", "owes you ₹500", "paid 24 Dec". A bill recorded before
 * 2026-12-22 may be one they paid part of: then you owe them. */
fun standing(p: SharedPerson, today: String, money: (String) -> String): String {
    val payable = p.direction == "payable"
    if (signOf(p.outstanding) != Sign.NONE) {
        val word = if (payable) "you owe them" else "owes you"
        return if (money(p.outstanding) == money(p.share)) word else "$word ${money(p.outstanding)}"
    }
    val day = p.settledOn ?: return "nothing owed"
    return (if (payable) "you paid " else "paid ") + shortDate(day, today)
}

/** "Expense", with who added or changed it when an assistant did. */
fun slipKind(d: TransactionDetails): String = listOfNotNull(
    when (d.row.kind) {
        "expense" -> "Expense"
        "income" -> "Income"
        else -> "Transfer"
    },
    d.addedBy?.let { "added by $it" },
    d.changedBy?.let { "changed by $it" },
).joinToString(", ")

private fun accountItem(line: DetailLine, today: String): SlipItem {
    val icon = line.icon
    val mine = line.contactId == null && icon != null
    return SlipItem(
        mark = if (mine) SlipMark.Account(icon.orEmpty(), line.inBudget) else SlipMark.Tile(PERSON_ICON),
        name = line.name,
        sub = line.postedOn?.let { "on " + shortDate(it, today) },
        amount = line.amount,
        goal = when {
            line.contactId != null -> SlipGoal.Page("person/${line.contactId}")
            icon == OPENING_ICON || line.accountId == null -> null
            else -> SlipGoal.Page("account/${line.accountId}")
        },
    )
}

private fun categoryItems(d: TransactionDetails): List<SlipItem> {
    val c = d.categories?.takeIf { it.kind != "none" } ?: return emptyList()
    val goal = SlipGoal.SplitCategories.takeIf { c.editable }
    val chosen = c.parts.map { SlipItem(SlipMark.Tile(it.icon.ifEmpty { "circle-dashed" }, it.tint), it.name, amount = it.amount, goal = goal) }
    if (signOf(c.left) != Sign.IN) return chosen
    return chosen + SlipItem(SlipMark.Missing(envelope = false), "None yet", amount = c.left, goal = goal)
}

private fun envelopeItems(d: TransactionDetails, money: (String) -> String): List<SlipItem> {
    val e = d.envelopes ?: return emptyList()
    return buildList {
        e.parts.forEach { p ->
            val left = p.balance?.let { if (signOf(it) == Sign.OUT) "${money(it.removePrefix("-"))} short" else "${money(it)} left" }
            add(SlipItem(SlipMark.Envelope, p.name, left, p.amount, goal = SlipGoal.SplitEnvelopes))
        }
        if (e.direction != "none" && signOf(e.left) == Sign.IN) {
            // Money coming in belongs in Unallocated, and so does an opening balance going out: neither is unfinished.
            val settled = e.direction == "in" || (d.fromLines + d.toLines).any { it.icon == OPENING_ICON }
            add(
                SlipItem(
                    if (settled) SlipMark.Envelope else SlipMark.Missing(envelope = true),
                    if (settled) "Unallocated" else "None yet",
                    amount = e.left,
                    goal = SlipGoal.SplitEnvelopes,
                ),
            )
        }
        if (signOf(e.dues) == Sign.IN) add(SlipItem(SlipMark.Envelope, "Credit Dues", amount = e.dues))
    }
}

/** The slip's groups in their order. [money] writes an amount with its currency. */
fun slipGroups(d: TransactionDetails, today: String, money: (String) -> String): List<SlipGroup> {
    val kind = d.row.kind
    // A line without an account is a category's or what waits for one: the Category group says those.
    val from = d.fromLines.filter { it.accountId != null }
    val to = d.toLines.filter { it.accountId != null }
    val people = d.sharedWith?.people.orEmpty()
    val shared = people.map { it.contactId }.toSet()

    // On an expense the money's far side is what it was spent on, so a person there is one it was shared with.
    val far = when (kind) {
        "expense" -> to
        "income" -> from
        else -> emptyList()
    }
    val alongside = far.filter { it.contactId != null && it.contactId !in shared }
    val fromItems = from.filter { kind != "income" || it.contactId == null }.map { accountItem(it, today) }
    val toItems = to.filter { kind != "expense" || it.contactId == null }.map { accountItem(it, today) }
    val with = people.map { p ->
        SlipItem(SlipMark.Tile(PERSON_ICON), p.name, standing(p, today, money), p.share, goal = SlipGoal.Page("person/${p.contactId}"))
    } + alongside.map { accountItem(it, today) }
    val related = (d.relatedTo?.let { listOf(it) } ?: d.related).map { r ->
        SlipItem(
            SlipMark.Tile(r.icon.ifEmpty { "circle-dashed" }, r.tint),
            r.title,
            shortDate(r.date, today),
            r.amount,
            signOfKind(r.kind),
            SlipGoal.Page("entry/${r.id}"),
        )
    }

    // An amount only where it says something: one of several, or not the whole.
    fun needed(items: List<SlipItem>): List<SlipItem> {
        val only = items.singleOrNull() ?: return items
        val whole = money(only.amount.orEmpty().removePrefix("-")) == money(d.row.amount)
        return listOf(if (whole) only.copy(amount = null) else only)
    }
    val accounts = listOf(SlipGroup("From", needed(fromItems)), SlipGroup(if (kind == "income") "Into" else "To", needed(toItems)))
    // Money in reads the other way round: where it went first, then where it came from.
    val groups = (if (kind == "income") accounts.reversed() else accounts) + listOf(
        SlipGroup("Category", needed(categoryItems(d))),
        SlipGroup("Envelope", needed(envelopeItems(d, money))),
        SlipGroup("With", with),
        SlipGroup("Related", related),
    )
    return groups.filter { it.items.isNotEmpty() }
        .map { group -> group.copy(items = group.items.map { it.copy(amount = it.amount?.removePrefix("-")) }) }
}
