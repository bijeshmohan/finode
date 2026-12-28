package app.finode.data.books

import app.finode.data.api.AppliedFilter
import app.finode.data.api.DayTotal
import app.finode.data.api.FilterChoice
import app.finode.data.api.FilterOptions
import app.finode.data.api.FilterSummary
import app.finode.data.api.ListFilter
import app.finode.data.api.TransactionsView
import java.math.BigDecimal
import java.time.LocalDate
import java.time.YearMonth

/** Of the days that have an entry, the one nearest to a stretch that has none: the latest before it, or else the earliest
 * after it, up to [today] (null: any day). Null when the stretch has one (services/ledger/account.py nearest). */
fun nearestDay(days: List<String>, first: String, last: String, today: String? = null): String? {
    val known = if (today == null) days else days.filter { it <= today }
    if (known.any { it in first..last }) return null
    return known.filter { it < first }.maxOrNull() ?: known.minOrNull()
}

/** The Transactions page and its filters (services/pages/transaction_rows.py month_list and filter_options). */
class ListPages(private val ledger: Ledger, private val today: LocalDate) {
    private val rows = EntryRows(ledger)

    fun transactions(
        month: String? = null,
        filter: ListFilter = ListFilter(),
        text: String = "",
        kind: String? = null,
        offset: Int = 0,
        limit: Int = PAGE,
    ): TransactionsView {
        val day = today.toString()
        val picked = pickedMonth(month, today)
        val current = picked == YearMonth.from(today)
        val matches = matcher(filter, text.trim(), kind)
        val first = picked.atDay(1).toString()
        val last = minOf(picked.atEndOfMonth().toString(), day)
        val found = ledger.entries.asReversed().filter { it.date in first..last && matches(it) }
        val shown = wholeDays(found, offset, limit) { it.date }.map(rows::row)
        val ahead = if (current && offset == 0) ledger.entries.filter { it.date > day && matches(it) }.take(MOST_AHEAD).map(rows::upcoming) else emptyList()
        return TransactionsView(
            month = picked.toString(),
            isCurrent = current,
            rows = shown,
            total = found.size,
            summary = if (narrowing(filter)) summary(found) else null,
            upcoming = ahead,
            upcomingTotal = if (ahead.isEmpty() || ahead.any { it.kind == "income" }) null else ahead.total { it.amount },
            applied = applied(filter),
            days = shown.groupBy { it.date }.mapNotNull { (date, on) ->
                val spent = on.filter { it.kind == "expense" }
                if (on.size > 1 && spent.isNotEmpty()) DayTotal(date, spent.total { it.amount }) else null
            },
            nearest = if (found.isEmpty() && wholeList(filter) && text.isBlank() && kind.isNullOrEmpty()) {
                nearestDay(ledger.entries.filter(matches).map { it.date }, first, last, day)
            } else {
                null
            },
            months = if (offset == 0) monthBars(ledger.entries.filter(matches).map { it.date to counted(it, kind) }, today) else emptyList(),
        )
    }

    /** What an entry adds to its month's bar: its amount when it is of the [kind] asked for, spending without one. */
    private fun counted(entry: EntryRow, kind: String?): BigDecimal {
        val lines = ledger.linesOf(entry.id)
        val counts = !kind.isNullOrEmpty() || rows.kind(lines) == "expense"
        return if (counts) lines.filter { it.debit }.fold(ZERO) { sum, l -> sum + l.amount } else ZERO
    }

    /** Everything, or all of one tag: a list with a page of its own, whose quiet month says where to go next. */
    private fun wholeList(filter: ListFilter) = listOf(filter.account, filter.category, filter.merchant?.trim()).all { it.isNullOrEmpty() }

    private fun <T> List<T>.total(amount: (T) -> String): String =
        fold(ZERO) { sum, item -> sum + BigDecimal(amount(item)) }.toPlainString()

    private fun narrowing(filter: ListFilter) =
        listOf(filter.account, filter.category, filter.merchant?.trim(), filter.tag?.let(::cleanTag)).any { !it.isNullOrEmpty() }

    private fun matcher(filter: ListFilter, text: String, kind: String?): (EntryRow) -> Boolean {
        val accounts = filter.account?.ifEmpty { null }?.let(ledger::subtree)
        val category = filter.category?.ifEmpty { null }
        val merchant = filter.merchant?.trim()?.ifEmpty { null }
        val tag = filter.tag?.let(::cleanTag)?.ifEmpty { null }
        val asked = kind?.takeIf { it in KINDS }
        return { entry ->
            val lines = ledger.linesOf(entry.id)
            (accounts == null || lines.any { it.accountId in accounts }) &&
                (category == null || lines.any { it.accountId == category }) &&
                (merchant == null || entry.payee?.lowercase() == merchant.lowercase()) &&
                (tag == null || tag in ledger.tagsOf(entry.id)) &&
                (asked == null || rows.kind(lines) == asked) &&
                (text.isEmpty() || says(entry, lines, text))
        }
    }

    private fun says(entry: EntryRow, lines: List<Line>, text: String): Boolean =
        entry.payee?.contains(text, ignoreCase = true) == true ||
            entry.comment?.contains(text, ignoreCase = true) == true ||
            lines.any { ledger.accounts[it.accountId]?.name?.contains(text, ignoreCase = true) == true }

    /** How many entries match and, when they all go one way, what they come to. */
    private fun summary(found: List<EntryRow>): FilterSummary {
        val all = found.map(rows::row)
        val word = when (all.map { it.kind }.distinct().singleOrNull()) {
            "expense" -> "spent"
            "income" -> "earned"
            else -> ""
        }
        return FilterSummary(all.size, if (word.isEmpty()) null else all.total { it.amount }, word)
    }

    private fun applied(filter: ListFilter): List<AppliedFilter> = listOfNotNull(
        filter.account?.ifEmpty { null }?.let { AppliedFilter("account", "Account", ledger.nameOf(it)) },
        filter.category?.ifEmpty { null }?.let { AppliedFilter("category", "Category", ledger.nameOf(it)) },
        filter.merchant?.trim()?.ifEmpty { null }?.let { AppliedFilter("merchant", "Merchant", it) },
        filter.tag?.trim()?.ifEmpty { null }?.let { AppliedFilter("tag", "Tag", cleanTag(it)) },
    )

    fun filters(): FilterOptions {
        val accounts = mutableListOf<FilterChoice>()
        fun walk(account: AccountRow, depth: Int) {
            ledger.children[account.id].orEmpty()
                .filter { it.contactId == null && it.systemKey !in CONTACT_PARENTS }
                .sortedWith(compareBy({ TYPE_NAMES.keys.indexOf(it.type ?: it.systemKey).let { i -> if (i < 0) TYPE_NAMES.size else i } }, { it.name.lowercase() }))
                .forEach {
                    accounts += FilterChoice(it.id, it.name, if (depth > 0) account.name else "")
                    walk(it, depth + 1)
                }
        }
        val roots = ledger.accounts.values.filter { it.parentId == null }
        listOf("Assets", "Liabilities", "Equity").forEach { name -> roots.firstOrNull { it.name == name }?.let { walk(it, 0) } }
        return FilterOptions(accounts, categories(), payees())
    }

    /** Income's categories, then Expenses', by name; each root is that side's Uncategorised. Closed ones stay. */
    private fun categories(): List<FilterChoice> = listOf("Income", "Expenses").flatMap { name ->
        val root = ledger.accounts.values.firstOrNull { it.parentId == null && it.name == name } ?: return@flatMap emptyList()
        (ledger.children[root.id].orEmpty().map { FilterChoice(it.id, it.name) } + FilterChoice(root.id, UNCATEGORISED_NAME))
            .sortedBy { it.name.lowercase() }
    }

    /** Who was paid or paid you, most used first, one spelling each. */
    internal fun payees(): List<String> = ledger.entries
        .mapNotNull { it.payee }
        .filter { it.isNotEmpty() && it !in SYSTEM_PAYEES }
        .groupBy { it.lowercase() }.entries
        .sortedWith(compareByDescending<Map.Entry<String, List<String>>> { it.value.size }.thenBy { it.key })
        .take(MOST_PAYEES)
        .map { it.value.max() }

    companion object {
        const val PAGE = 25
        private const val MOST_AHEAD = 100
        private const val MOST_PAYEES = 300
        private val KINDS = setOf("expense", "income", "transfer")
        private val SYSTEM_PAYEES = setOf("Opening balance", "Balance adjustment")

        /** A tag as someone searching types it: "#Goa-Trip" is goa-trip. */
        fun cleanTag(typed: String): String = typed.trim().trimStart('#').trim().lowercase()
    }
}
