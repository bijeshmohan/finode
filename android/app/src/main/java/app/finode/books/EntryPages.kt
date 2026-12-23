package app.finode.books

import app.finode.api.ComingDay
import app.finode.api.ComingRow
import app.finode.api.ComingUpView
import app.finode.api.DetailLine
import app.finode.api.DetailRow
import app.finode.api.PersonRef
import app.finode.api.SharedPerson
import app.finode.api.SharedWith
import app.finode.api.TagRead
import app.finode.api.TodoBill
import app.finode.api.TodoView
import app.finode.api.TransactionDetails
import java.math.BigDecimal
import java.time.LocalDate
import java.time.YearMonth

/** An entry's own page (services/transaction_rows.py transaction_details), and the small lists: Coming up, the to-do
 * bell and Tags. */
class EntryPages(private val ledger: Ledger, private val today: LocalDate, private val sorting: SortingPages) {
    private val rows = EntryRows(ledger)

    internal fun row(entry: EntryRow): DetailRow =
        rows.row(entry).let { DetailRow(it.id, it.title, it.amount, it.kind, it.date, it.icon, it.line) }

    fun entry(entryId: String): TransactionDetails? {
        val entry = ledger.entriesById[entryId] ?: return null
        val lines = ledger.linesOf(entryId)
        val row = row(entry)
        fun side(debit: Boolean) = lines.filter { it.debit == debit }.map { line ->
            val unsorted = ledger.isCategoryLine(line) && ledger.categoryOf(line) == null
            DetailLine(if (unsorted) UNCATEGORISED_NAME else ledger.nameOf(line.accountId), line.row.amount, line.row.postedOn.takeIf { it != entry.date })
        }
        val (from, to) = SIDE_LABELS.getValue(row.kind)
        // What people made of the entry. A gift only names the person: that entry is an ordinary one.
        val dealings = ledger.dealingsOf[entryId].orEmpty().filter { it.purpose != "gift" }
        val made = entry.createdVia.orEmpty()
        val changed = entry.updatedVia.orEmpty()
        val byAssistant = made.startsWith(ASSISTANT) || changed.startsWith(ASSISTANT)
        return TransactionDetails(
            row = row,
            fromLabel = from,
            fromLines = side(debit = false),
            toLabel = to,
            toLines = side(debit = true),
            comment = entry.comment,
            tags = ledger.tagsOf(entryId),
            relatedTo = entry.relatedId?.let(ledger.entriesById::get)?.let(::row),
            related = ledger.relatedTo[entryId].orEmpty().map(::row),
            person = dealings.firstOrNull()?.let { ledger.contacts[it.contactId] }?.let { PersonRef(it.id, it.name) },
            withNames = dealings.mapNotNull { ledger.contacts[it.contactId]?.name }.distinct().sorted(),
            source = entry.source,
            addedBy = if (byAssistant && made.isNotEmpty()) who(made) else null,
            changedBy = if (byAssistant && changed.isNotEmpty() && changed != made) who(changed) else null,
            categories = sorting.split(entryId),
            envelopes = sorting.envelopeSplit(entryId),
            sharedWith = if (dealings.isNotEmpty() && dealings.all { it.purpose == "expense" }) sharedWith(entryId) else null,
        )
    }

    /** Who shares a recorded bill and what each still owes on it, with the day it was paid back. */
    private fun sharedWith(entryId: String): SharedWith? {
        val shares = ledger.sharesOf(entryId).ifEmpty { return null }
        val owed = ledger.obligations.filter { it.entryId == entryId }.associateBy { it.contactId }
        val people = shares.mapNotNull { share ->
            val contact = ledger.contacts[share.contactId] ?: return@mapNotNull null
            val obligation = owed[contact.id]
            val settled = obligation?.let { ledger.settlementsOf[it.id] }.orEmpty()
            val left = if (obligation == null) ZERO else settled.fold(BigDecimal(obligation.amount)) { sum, s -> sum - BigDecimal(s.amount) }
            SharedPerson(
                contactId = contact.id,
                name = contact.name,
                share = share.amount,
                direction = if (obligation?.direction == "payable") "payable" else "receivable",
                outstanding = left.toPlainString(),
                settledOn = if (left.signum() <= 0) settled.mapNotNull { ledger.entriesById[it.entryId]?.date }.maxOrNull() else null,
            )
        }
        return SharedWith(
            yourShare = shares.firstOrNull { it.isSelf }?.amount ?: ZERO.toPlainString(),
            stillOwed = people.filter { it.direction == "receivable" }.fold(ZERO) { sum, p -> sum + BigDecimal(p.outstanding) }.toPlainString(),
            people = people,
        )
    }

    /** Who entered or changed an entry, for people. */
    private fun who(origin: String): String = when (origin) {
        "web" -> "the app"
        "api" -> "the API"
        "import" -> "an import"
        "recurring" -> "a recurring transaction"
        else -> origin.removePrefix(ASSISTANT)
    }

    /** What is coming up for the budget after today, to the end of this month, by day. */
    fun comingUp(): ComingUpView {
        val last = YearMonth.from(today).atEndOfMonth().toString()
        val ahead = ledger.entries.asReversed().filter { it.date > today.toString() && it.date <= last }.take(MOST_AHEAD)
            .filter { entry -> ledger.linesOf(entry.id).any { ledger.accounts[it.accountId]?.type in BUDGET_TYPES } }
            .sortedWith(compareBy({ it.date }, { it.payee.orEmpty().lowercase() }))
        return ComingUpView(ahead.groupBy { it.date }.map { (date, on) -> ComingDay(date, on.map(::comingRow)) })
    }

    private fun comingRow(entry: EntryRow): ComingRow {
        val lines = ledger.linesOf(entry.id)
        val (unnamed, line) = rows.words(lines, !entry.payee.isNullOrEmpty(), null)
        return ComingRow(
            title = entry.payee?.ifEmpty { null } ?: unnamed,
            amount = lines.filter { it.debit }.sum().toPlainString(),
            kind = rows.kind(lines),
            icon = rows.icon(lines),
            tint = rows.tint(lines),
            line = line,
            transactionId = entry.id,
        )
    }

    /** Card bills due soon or overdue, the most overdue first. */
    fun todo(): TodoView {
        val bills = ledger.accounts.values
            .filter { ledger.root(it.id) == "Liabilities" && it.closedOn == null }
            .mapNotNull { account -> Cards.bill(account, ledger.linesOn(account.id), today)?.let { account to it } }
            .filter { (_, bill) -> BigDecimal(bill.bill).signum() > 0 && bill.daysToDue <= Cards.DUE_SOON_DAYS }
            .sortedWith(compareBy({ it.second.daysToDue }, { ledger.path(it.first) }))
            .map { (account, bill) -> TodoBill(account.id, account.name, bill.bill, bill.dueDate, bill.daysToDue) }
        return TodoView(bills, bills.size)
    }

    /** The person's tags, the most used first. */
    fun tags(): List<TagRead> = ledger.tagUses
        .map { (tag, on) -> TagRead(tag, on.size, on.maxOf { it.date }) }
        .sortedWith(compareByDescending<TagRead> { it.uses }.thenBy { it.tag })

    private companion object {
        const val ASSISTANT = "mcp:"
        const val MOST_AHEAD = 200
        val SIDE_LABELS = mapOf(
            "expense" to ("Paid from" to "Spent on"),
            "income" to ("Earned from" to "Paid into"),
            "transfer" to ("From" to "To"),
        )
    }
}
