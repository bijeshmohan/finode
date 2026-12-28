package app.finode.data.books

import app.finode.data.api.ComingDay
import app.finode.data.api.ComingRow
import app.finode.data.api.ComingUpView
import app.finode.data.api.DetailLine
import app.finode.data.api.DetailRow
import app.finode.data.api.ContactRef
import app.finode.data.api.SharedContact
import app.finode.data.api.SharedWith
import app.finode.data.api.TagRead
import app.finode.data.api.TodoBill
import app.finode.data.api.TodoView
import app.finode.data.api.TransactionDetails
import java.math.BigDecimal
import java.time.LocalDate
import java.time.YearMonth

/** An entry's own page (services/pages/transaction_rows.py transaction_details), and the small lists: Coming up, the to-do
 * bell and Tags. */
class EntryPages(private val ledger: Ledger, private val today: LocalDate, private val sorting: SortingPages) {
    private val rows = EntryRows(ledger)

    internal fun row(entry: EntryRow): DetailRow =
        rows.row(entry).let { DetailRow(it.id, it.title, it.amount, it.kind, it.date, it.icon, it.line, it.tint) }

    fun entry(entryId: String): TransactionDetails? {
        val entry = ledger.entriesById[entryId] ?: return null
        val lines = ledger.linesOf(entryId)
        val row = row(entry)
        fun side(debit: Boolean) = lines.filter { it.debit == debit }.map { line ->
            val unsorted = ledger.isCategoryLine(line) && ledger.categoryOf(line) == null
            val said = DetailLine(
                if (unsorted) UNCATEGORISED_NAME else ledger.nameOf(line.accountId),
                line.row.amount,
                line.row.postedOn.takeIf { it != entry.date },
            )
            if (ledger.isCategoryLine(line)) return@map said
            val account = ledger.accounts[line.accountId]
            said.copy(
                accountId = line.accountId,
                icon = when {
                    account?.contactId != null -> "user"
                    line.accountId == ledger.openingBalances -> "flag"
                    else -> TYPE_ICONS[account?.type]
                },
                contactId = account?.contactId,
                inBudget = account?.type in BUDGET_TYPES,
            )
        }
        val (from, to) = SIDE_LABELS.getValue(row.kind)
        // What contacts made of the entry. A gift only names the person: that entry is an ordinary one.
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
            contact = dealings.firstOrNull()?.let { ledger.contacts[it.contactId] }?.let { ContactRef(it.id, it.name) },
            loanLike = editedHere(entryId, dealings.map { it.purpose }.toSet()),
            withNames = dealings.mapNotNull { ledger.contacts[it.contactId]?.name }.distinct().sorted(),
            source = entry.source,
            addedBy = if (byAssistant && made.isNotEmpty()) who(made) else null,
            changedBy = if (byAssistant && changed.isNotEmpty() && changed != made) who(changed) else null,
            categories = sorting.split(entryId),
            envelopes = sorting.envelopeSplit(entryId),
            sharedWith = if (dealings.isNotEmpty() && dealings.all { it.purpose == "expense" }) sharedWith(entryId) else null,
        )
    }

    /** Whether an entry made with contacts is changed on its own page: a loan, a borrowing, income shared, or a bill shared
     * (unless a friend paid part of it, before 2026-12-22: the form cannot say that any more). */
    private fun editedHere(entryId: String, purposes: Set<String>): Boolean {
        if (purposes.isEmpty()) return false
        if (setOf("loan", "borrowing").containsAll(purposes) || purposes == setOf("income")) return true
        val shares = ledger.sharesOf(entryId)
        if (purposes != setOf("expense") || shares.isEmpty()) return false
        val owed = ledger.obligations.filter { it.entryId == entryId && it.direction == "receivable" }.associateBy { it.contactId }
        return shares.filter { it.contactId != null }.all { share ->
            BigDecimal(share.amount).compareTo(owed[share.contactId]?.let { BigDecimal(it.amount) } ?: ZERO) == 0
        }
    }

    /** Who shares a recorded bill and what each still owes on it, with the day it was paid back. */
    private fun sharedWith(entryId: String): SharedWith? {
        val shares = ledger.sharesOf(entryId).ifEmpty { return null }
        val owed = ledger.obligations.filter { it.entryId == entryId }.associateBy { it.contactId }
        val contacts = shares.mapNotNull { share ->
            val contact = ledger.contacts[share.contactId] ?: return@mapNotNull null
            val obligation = owed[contact.id]
            val settled = obligation?.let { ledger.settlementsOf[it.id] }.orEmpty()
            val left = if (obligation == null) ZERO else settled.fold(BigDecimal(obligation.amount)) { sum, s -> sum - BigDecimal(s.amount) }
            SharedContact(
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
            stillOwed = contacts.filter { it.direction == "receivable" }.fold(ZERO) { sum, p -> sum + BigDecimal(p.outstanding) }.toPlainString(),
            contacts = contacts,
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

    /** Card bills due soon or overdue, the most overdue first, and the one that comes after them. */
    fun todo(): TodoView {
        val bills = ledger.accounts.values
            .filter { ledger.root(it.id) == "Liabilities" && it.closedOn == null }
            .mapNotNull { account -> Cards.bill(account, ledger.linesOn(account.id), today)?.let { account to it } }
            .filter { (_, bill) -> BigDecimal(bill.bill).signum() > 0 }
            .sortedWith(compareBy({ it.second.daysToDue }, { ledger.path(it.first) }))
            .map { (account, bill) -> TodoBill(account.id, account.name, bill.bill, bill.dueDate, bill.daysToDue) }
        val due = bills.filter { it.daysToDue <= Cards.DUE_SOON_DAYS }
        return TodoView(due, due.size, nextBill = bills.firstOrNull { it.daysToDue > Cards.DUE_SOON_DAYS })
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
