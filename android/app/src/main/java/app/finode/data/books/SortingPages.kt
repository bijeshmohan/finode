package app.finode.data.books

import app.finode.data.api.CategoriesView
import app.finode.data.api.CategoryPart
import app.finode.data.api.CategoryRowRead
import app.finode.data.api.CategorySplit
import app.finode.data.api.CategoryView
import app.finode.data.api.EnvelopesView
import app.finode.data.api.RegisterRow
import app.finode.data.api.ToSortEntry
import app.finode.data.api.ToSortView
import java.math.BigDecimal
import java.time.LocalDate
import java.time.YearMonth

/** Categories, and the entries that wait for a category or an envelope (services/ledger/categorise.py and
 * services/pages/categories_view.py). */
class SortingPages(private val ledger: Ledger, private val today: LocalDate, private val envelopes: EnvelopePages) {
    private val rows = EntryRows(ledger)

    private class Waits(val kind: String, val amount: BigDecimal)

    private fun kindOf(line: Line) = if (ledger.root(line.accountId) == "Income") "income" else "expense"

    /** Spending adds with a debit, earning with a credit. */
    private fun signed(line: Line, kind: String) = if (line.debit == (kind == "expense")) line.amount else line.amount.negate()

    /** What waits for a category on each entry: its lines on Expenses or Income themselves. An entry that is part of
     * what was done with a contact waits for nothing, but for the owner's own share of a bill. */
    private val uncategorised: Map<String, Waits> by lazy {
        val found = linkedMapOf<String, Waits>()
        for (entry in ledger.entries) {
            val lines = ledger.linesOf(entry.id).filter { ledger.isCategoryLine(it) && ledger.categoryOf(it) == null }
            if (lines.isEmpty() || ledger.ownedByContacts(entry.id, SHARED_BILL)) continue
            val amounts = lines.groupBy(::kindOf).mapValues { (kind, on) -> on.fold(ZERO) { sum, l -> sum + signed(l, kind) } }
            val expense = amounts["expense"]
            val kind = if ((expense != null && expense.signum() != 0) || "income" !in amounts) "expense" else "income"
            found[entry.id] = Waits(kind, amounts.getValue(kind))
        }
        found
    }

    private val toSort: Set<String> by lazy { envelopes.waiting.keys + uncategorised.keys }

    fun envelopes(): EnvelopesView = envelopes.envelopes(toSort.size)

    /** The entries to sort, newest first: each with what is in no envelope and what has no category. */
    fun toSort(): ToSortView {
        val unfiled = envelopes.waiting
        return ToSortView(
            count = toSort.size,
            envelopeTotal = unfiled.values.fold(ZERO, BigDecimal::add).toPlainString(),
            uncategorised = uncategorised.size,
            entries = ledger.entries.asReversed().filter { it.id in toSort }.take(SHOWN).map { entry ->
                val waits = uncategorised[entry.id]
                ToSortEntry(
                    row = rows.row(entry),
                    envelopeLeft = (unfiled[entry.id] ?: ZERO).toPlainString(),
                    categoryLeft = (waits?.amount ?: ZERO).toPlainString(),
                    kind = waits?.kind ?: "none",
                )
            },
        )
    }

    /** The open categories of one kind, by name. */
    fun categories(tab: String): CategoriesView {
        val kind = if (tab == "income") "income" else "expense"
        val root = if (kind == "income") "Income" else "Expenses"
        return CategoriesView(
            tab = kind,
            rows = ledger.accounts.values
                .filter { ledger.isCategory(it) && ledger.root(it.id) == root && it.closedOn == null }
                .sortedBy { it.name.lowercase() }
                .map { CategoryRowRead(it.id, it.name, it.icon ?: EntryRows.UNCATEGORISED, it.tint) },
        )
    }

    /** A category's page for a month (Uncategorised is the root itself), or null when there is no such category. */
    fun category(categoryId: String, month: String?): CategoryView? {
        val account = ledger.accounts[categoryId]?.takeIf { ledger.root(it.id) in CATEGORY_ROOTS } ?: return null
        val builtIn = account.parentId == null
        val earning = ledger.root(categoryId) == "Income"
        val kind = if (earning) "income" else "expense"
        val now = YearMonth.from(today)
        val picked = if (earning) pickedMonth(month, today) else monthOrNull(month) ?: now
        val first = picked.atDay(1).toString()
        val last = minOf(picked.atEndOfMonth().toString(), today.toString())
        val found = ledger.linesOn(categoryId).filter { it.entry.date in first..last }.groupBy { it.entry }
            .mapValues { (_, lines) -> lines.fold(ZERO) { sum, l -> sum + signed(l, kind) } }
            .entries.sortedWith(compareBy({ it.key.date }, { it.key.created }, { it.key.id })).asReversed()
        return CategoryView(
            id = account.id,
            builtIn = builtIn,
            closedOn = account.closedOn,
            canDelete = !builtIn && account.closedOn == null,
            name = if (builtIn) UNCATEGORISED_NAME else account.name,
            icon = account.icon.takeUnless { builtIn } ?: EntryRows.UNCATEGORISED,
            tint = account.tint.takeUnless { builtIn },
            kind = kind,
            month = picked.toString(),
            isCurrent = picked == now,
            total = found.fold(ZERO) { sum, (_, change) -> sum + change }.toPlainString(),
            entries = found.map { (entry, change) -> registerRow(entry, change, earning) },
            nearest = nearestDay(ledger.linesOn(categoryId).map { it.entry.date }, first, last, today.toString()),
            months = monthBars(ledger.linesOn(categoryId).map { it.entry.date to signed(it, kind) }, today),
        )
    }

    /** Signed as the money went: what was earned (or a refund of spending) came in, the rest went out. */
    private fun registerRow(entry: EntryRow, change: BigDecimal, earning: Boolean): RegisterRow {
        val accounts = ledger.linesOf(entry.id).filterNot(ledger::isCategoryLine)
            .mapNotNull { ledger.accounts[it.accountId]?.name }.distinct()
        val into = (change.signum() > 0) == earning
        return RegisterRow(
            id = entry.id,
            date = entry.date,
            title = entry.payee?.ifEmpty { null } ?: accounts.joinToString(", "),
            sub = entry.comment.orEmpty(),
            amount = change.abs().toPlainString(),
            inflow = into,
            outflow = !into,
        )
    }

    /** How an entry's expense or income is split across categories, and what still waits on the root. */
    fun split(entryId: String): CategorySplit {
        val lines = ledger.linesOf(entryId).filter(ledger::isCategoryLine)
        if (lines.isEmpty()) return CategorySplit(kind = "none", editable = false)
        val kinds = lines.map(::kindOf).toSet()
        val kind = if ("expense" in kinds) "expense" else "income"
        val reason = when {
            kinds.size > 1 || lines.any { it.debit != (kind == "expense") } ->
                "This entry mixes money in and out: change its categories on Edit."
            ledger.ownedByContacts(entryId, SHARED_BILL) ->
                "This is part of what you did with a contact: change it from their page."
            else -> null
        }
        val amounts = lines.filter { kindOf(it) == kind }.groupBy { it.accountId }
            .mapValues { (_, on) -> on.fold(ZERO) { sum, l -> sum + signed(l, kind) } }
        val total = amounts.values.fold(ZERO, BigDecimal::add)
        val parts = amounts.mapNotNull { (id, amount) -> ledger.accounts[id]?.takeIf { it.parentId != null }?.to(amount) }
            .sortedByDescending { it.second }
        val split = parts.fold(ZERO) { sum, (_, amount) -> sum + amount }
        return CategorySplit(
            kind = kind,
            total = total.toPlainString(),
            split = split.toPlainString(),
            left = (total - split).toPlainString(),
            parts = parts.map { (c, amount) -> CategoryPart(c.id, c.name, c.icon ?: EntryRows.UNCATEGORISED, c.tint, amount.toPlainString()) },
            editable = reason == null,
            reason = reason,
        )
    }

    fun envelopeSplit(entryId: String) = envelopes.split(entryId)

    private companion object {
        const val SHOWN = 50
        const val SHARED_BILL = "expense"
    }
}
