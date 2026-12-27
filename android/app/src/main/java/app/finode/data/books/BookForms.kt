package app.finode.data.books

import app.finode.data.api.AccountFormView
import app.finode.data.api.AccountTypeChoice
import app.finode.data.api.CategoryFormView
import app.finode.data.api.EnvelopeInfo
import app.finode.data.api.EnvelopeMerge
import java.time.LocalDate

/** The forms of an account, a category and an envelope (services/pages/accounts_view.py and categories_view.py), what
 * merging two envelopes would do, and the tags the Add page offers. */
class BookForms(private val ledger: Ledger, today: LocalDate) {
    private val today = today.toString()

    /** The form of an account ([accountId]), or of a new one. Null when it is not in the books. */
    fun account(accountId: String?): AccountFormView? {
        if (accountId == null) return AccountFormView(types = ledger.typeOrder.map { AccountTypeChoice(it, TYPE_NAMES.getValue(it), TYPE_ICONS.getValue(it)) })
        val account = ledger.accounts[accountId] ?: return null
        return AccountFormView(
            editing = true,
            name = account.name,
            details = account.details,
            balance = ledger.balance(accountId, today).toPlainString(),
            type = account.type,
            statementDay = account.statementDay,
            dueDay = account.dueDay,
            billRounding = account.billRounding,
        )
    }

    /** The form of a category, or of a new one of a [kind] (`expense` or `income`). */
    fun category(categoryId: String?, kind: String): CategoryFormView? {
        if (categoryId == null) return CategoryFormView(kind = if (kind == "income") "income" else "expense")
        val category = ledger.accounts[categoryId]?.takeIf { ledger.root(categoryId) in CATEGORY_ROOTS } ?: return null
        val builtIn = category.parentId == null
        return CategoryFormView(
            editing = true,
            kind = if (ledger.root(categoryId) == "Income") "income" else "expense",
            name = if (builtIn) UNCATEGORISED_NAME else category.name,
            icon = if (builtIn) EntryRows.UNCATEGORISED else category.icon,
            iconFixed = builtIn,
            tint = category.tint,
        )
    }

    fun envelope(envelopeId: String): EnvelopeInfo? = ledger.envelopes[envelopeId]?.takeIf { it.systemKey == null }
        ?.let { EnvelopeInfo(it.id, it.name, it.details, it.closedOn != null) }

    /** What making one envelope part of another would do. */
    fun merge(envelopeId: String, into: String): EnvelopeMerge? {
        val source = ledger.envelopes[envelopeId] ?: return null
        val target = ledger.envelopes[into] ?: return null
        fun held(id: String) = ledger.legs.filter { it.envelopeId == id && it.move.date <= today }.fold(ZERO) { sum, leg -> sum + leg.amount }
        val on = ledger.legs.filter { it.envelopeId == envelopeId }.map { it.move }
        // A move between the two says nothing once they are one: it goes.
        val between = ledger.legs.filter { it.envelopeId == into }.mapTo(mutableSetOf()) { it.move.id }
        val (moved, stays) = held(envelopeId) to held(into)
        return EnvelopeMerge(
            source = source.name,
            into = target.name,
            balanceMoved = moved.toPlainString(),
            intoBalance = stays.toPlainString(),
            balanceAfter = (moved + stays).toPlainString(),
            entriesMoved = on.mapNotNull { it.entryId }.distinct().size,
            fillsMoved = on.count { it.entryId == null && it.id !in between },
        )
    }

    /** Whether removing it closes it, because something is recorded on it, rather than deleting it. */
    fun categoryUsed(categoryId: String): Boolean = ledger.linesOn(categoryId).isNotEmpty()
    fun envelopeUsed(envelopeId: String): Boolean = ledger.legs.any { it.envelopeId == envelopeId }

    /** The tags for the Add page's row: those usually on this payee's entries first, then the most recently used. */
    fun tags(payee: String): List<String> {
        val wanted = payee.trim().lowercase()
        val theirs = ledger.tagUses.mapValues { (_, on) -> on.filter { wanted.isNotEmpty() && it.payee?.lowercase() == wanted } }.filterValues { it.isNotEmpty() }
        fun last(on: List<EntryRow>) = on.maxOf { it.date }
        val usual = theirs.keys.sortedWith(compareByDescending<String> { theirs.getValue(it).size }.thenByDescending { last(theirs.getValue(it)) }.thenBy { it })
        val recent = ledger.tagUses.keys.sortedWith(compareByDescending<String> { last(ledger.tagUses.getValue(it)) }.thenByDescending { ledger.tagUses.getValue(it).size }.thenBy { it })
        return (usual + recent).distinct().take(MOST_TAGS)
    }

    private companion object {
        const val MOST_TAGS = 12
    }
}
