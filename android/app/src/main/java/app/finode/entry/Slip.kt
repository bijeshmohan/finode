package app.finode.entry

import app.finode.data.api.DetailLine
import app.finode.data.api.SharedContact
import app.finode.data.api.TransactionDetails
import app.finode.money.Sign
import app.finode.money.shortDate
import app.finode.money.signOf
import app.finode.money.signOfKind

// Everything about one entry, in the cards of related rows that it is recorded in (2027-01-02, project files
// transaction-page/cards/): a group per fact with a quiet label at the left. What each row says is worked out here, as the
// web's Slip.tsx and iOS's Slip.swift do; ui/transactions/Slip.kt draws it.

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

/** The card a group stands in: under the entry's first line, with the accounts, or one of its own. */
enum class SlipPlace { TOP, ACCOUNTS, ENVELOPE, RELATED }

data class SlipGroup(val label: String, val items: List<SlipItem>, val place: SlipPlace)

/** From this many rows the slip draws them closer together, so a long entry still fits the screen. */
const val LONG_SLIP = 13

private const val OPENING_ICON = "flag"
private const val CONTACT_ICON = "user"

/** Where a contact's share of a bill stands: "owes you", "owes you ₹500", "paid 24 Dec". A bill recorded before
 * 2026-12-22 may be one they paid part of: then you owe them. */
fun standing(p: SharedContact, today: String, money: (String) -> String): String {
    val payable = p.direction == "payable"
    if (signOf(p.outstanding) != Sign.NONE) {
        val word = if (payable) "you owe them" else "owes you"
        return if (money(p.outstanding) == money(p.share)) word else "$word ${money(p.outstanding)}"
    }
    val day = p.settledOn ?: return "nothing owed"
    return (if (payable) "you paid " else "paid ") + shortDate(day, today)
}

private fun accountItem(line: DetailLine, today: String): SlipItem {
    val icon = line.icon
    val mine = line.contactId == null && icon != null
    return SlipItem(
        mark = if (mine) SlipMark.Account(icon.orEmpty(), line.inBudget) else SlipMark.Tile(CONTACT_ICON),
        name = line.name,
        sub = line.postedOn?.let { "on " + shortDate(it, today) },
        amount = line.amount,
        goal = when {
            line.contactId != null -> SlipGoal.Page("contact/${line.contactId}")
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
    return chosen + SlipItem(SlipMark.Missing(envelope = false), if (c.editable) "Choose a category" else "None yet", amount = c.left, goal = goal)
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
                    if (settled) "Unallocated" else "Choose an envelope",
                    amount = e.left,
                    goal = SlipGoal.SplitEnvelopes,
                ),
            )
        }
        if (signOf(e.dues) == Sign.IN) add(SlipItem(SlipMark.Envelope, "Credit Dues", amount = e.dues))
    }
}

/** The slip's groups, card by card in their order; the note and the tags stand between the last two. [money] writes an amount with its currency. */
fun slipGroups(d: TransactionDetails, today: String, money: (String) -> String): List<SlipGroup> {
    val kind = d.row.kind
    // A line without an account is a category's or what waits for one: the Category group says those.
    val from = d.fromLines.filter { it.accountId != null }
    val to = d.toLines.filter { it.accountId != null }
    val contacts = d.sharedWith?.contacts.orEmpty()
    val shared = contacts.map { it.contactId }.toSet()

    // On an expense the money's far side is what it was spent on, so a person there is one it was shared with.
    val far = when (kind) {
        "expense" -> to
        "income" -> from
        else -> emptyList()
    }
    val alongside = far.filter { it.contactId != null && it.contactId !in shared }
    val fromItems = from.filter { kind != "income" || it.contactId == null }.map { accountItem(it, today) }
    val toItems = to.filter { kind != "expense" || it.contactId == null }.map { accountItem(it, today) }
    val with = contacts.map { p ->
        SlipItem(SlipMark.Tile(CONTACT_ICON), p.name, standing(p, today, money), p.share, goal = SlipGoal.Page("contact/${p.contactId}"))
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
    // An expense's and an income's own account comes first; a transfer reads From, then Into.
    val paid = SlipGroup(if (kind == "expense") "Account" else "From", needed(fromItems), SlipPlace.ACCOUNTS)
    val reached = SlipGroup(if (kind == "income") "Account" else "Into", needed(toItems), SlipPlace.ACCOUNTS)
    val groups = listOf(SlipGroup("Split", with, SlipPlace.TOP)) +
        (if (kind == "income") listOf(reached, paid) else listOf(paid, reached)) +
        listOf(
            SlipGroup("Category", needed(categoryItems(d)), SlipPlace.ACCOUNTS),
            SlipGroup("Envelope", needed(envelopeItems(d, money)), SlipPlace.ENVELOPE),
            SlipGroup("Related", related, SlipPlace.RELATED),
        )
    return groups.filter { it.items.isNotEmpty() }
        .map { group -> group.copy(items = group.items.map { it.copy(amount = it.amount?.removePrefix("-")) }) }
}
