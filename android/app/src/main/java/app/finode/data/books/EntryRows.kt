package app.finode.data.books

import app.finode.data.api.LinePart
import app.finode.data.api.TransactionRow
import app.finode.data.api.UpcomingRow
import java.math.BigDecimal

/** How an entry reads in every list (services/pages/transaction_rows.py and services/ledger/row_icon.py): what it is called, its
 * second line, which way the money went, and the icon it leads with. */
class EntryRows(private val ledger: Ledger) {
    /** What a list says of a line's account: its name, and the icon beside it. */
    private fun label(line: Line): Pair<String, String?> {
        val account = ledger.accounts[line.accountId] ?: return "?" to null
        return when {
            ledger.isCategoryLine(line) -> (if (account.parentId == null) UNCATEGORISED_NAME else account.name) to null
            account.contactId != null -> account.name to CONTACT
            else -> account.name to TYPE_ICONS[account.type]
        }
    }

    /** Several lines as one piece: the name with the most money, then "(+N)" for the others. */
    private fun piece(lines: List<Line>, joint: String = ""): LinePart? {
        if (lines.isEmpty()) return null
        val totals = linkedMapOf<String, BigDecimal>()
        val icons = mutableMapOf<String, String?>()
        for (line in lines) {
            val (name, icon) = label(line)
            totals[name] = (totals[name] ?: ZERO) + line.amount
            if (name !in icons) icons[name] = icon
        }
        val top = totals.keys.minWith(compareByDescending<String> { totals.getValue(it) }.thenBy { it.lowercase() })
        return LinePart(joint, if (totals.size > 1) "$top (+${totals.size - 1})" else top, icons[top])
    }

    private fun isContact(line: Line) = ledger.accounts[line.accountId]?.contactId != null

    /** What a row is called without a payee, and its second line. */
    fun words(lines: List<Line>, payee: Boolean, note: String?): Pair<String, List<LinePart>> {
        val (debits, credits) = lines.partition { it.debit }
        val parts = mutableListOf<LinePart>()
        val title: String
        if (isOpening(lines)) {
            piece((debits + credits).filter { it.accountId != ledger.openingBalances })?.let { parts += it }
            title = parts.firstOrNull()?.text ?: ""
        } else {
            val spent = debits.filter(ledger::isCategoryLine)
            val earned = credits.filter(ledger::isCategoryLine)
            val into: LinePart?
            val pieces: List<LinePart?>
            if (spent.isNotEmpty() || earned.isNotEmpty()) {
                val spending = spent.sum() >= earned.sum()
                val (side, other) = if (spending) debits to credits else credits to debits
                val categories = side.filter(ledger::isCategoryLine)
                val category = piece(categories)
                val several = category.takeIf { categories.map { label(it).first }.distinct().size > 1 }
                val paidBy = piece(other.filter(::isContact), " · paid by ")
                val shared = piece(side.filter(::isContact), " · with ")
                into = if (spending) category else piece(other.filterNot(ledger::isCategoryLine))
                pieces = when {
                    payee -> listOf(several, paidBy, shared)
                    spending -> listOf(paidBy, shared)
                    else -> listOf(several)
                }
            } else {
                into = piece(debits, " to ")
                pieces = if (payee) listOf(piece(credits), into) else listOf(piece(credits))
            }
            parts += pieces.filterNotNull()
            title = into?.text ?: ""
        }
        if (!note.isNullOrEmpty()) parts += LinePart(" · ", note)
        parts.firstOrNull()?.takeIf { it.joint.isNotEmpty() }?.let {
            // The first piece drops the " · " before it but keeps its words: "With Anu", "Paid by Anu".
            val said = it.joint.removePrefix(" · ").removePrefix(" ")
            parts[0] = it.copy(joint = said.replaceFirstChar(Char::uppercase))
        }
        return title to parts
    }

    private fun isOpening(lines: List<Line>) = ledger.openingBalances != null && lines.any { it.accountId == ledger.openingBalances }

    fun kind(lines: List<Line>): String = when {
        lines.any { it.debit && ledger.root(it.accountId) == "Expenses" } -> "expense"
        lines.any { !it.debit && ledger.root(it.accountId) == "Income" } -> "income"
        else -> "transfer"
    }

    fun icon(lines: List<Line>): String {
        if (isOpening(lines)) return OPENING
        val labels = lines.filter(ledger::isCategoryLine).map { ledger.categoryOf(it) }.distinctBy { it?.id }
        return when {
            labels.size > 1 -> SEVERAL
            labels.size == 1 -> labels.single().let { if (it == null) UNCATEGORISED else it.icon ?: UNCATEGORISED }
            lines.any(::isContact) -> CONTACT
            else -> lines.filter { it.debit }.firstNotNullOfOrNull { TYPE_ICONS[ledger.accounts[it.accountId]?.type] } ?: TRANSFER
        }
    }

    fun tint(lines: List<Line>): String? =
        lines.filter(ledger::isCategoryLine).map { ledger.categoryOf(it) }.distinctBy { it?.id }.singleOrNull()?.tint

    fun row(entry: EntryRow): TransactionRow {
        val lines = ledger.linesOf(entry.id)
        // An opening balance or adjustment says nothing with the stock note.
        val note = entry.comment.takeUnless { isOpening(lines) && it == STOCK_OPENING_NOTE }
        val (unnamed, line) = words(lines, !entry.payee.isNullOrEmpty(), note)
        return TransactionRow(
            id = entry.id,
            date = entry.date,
            title = entry.payee?.ifEmpty { null } ?: unnamed,
            amount = lines.filter { it.debit }.sum().toPlainString(),
            kind = kind(lines),
            line = line,
            icon = icon(lines),
            tint = tint(lines),
        )
    }

    fun upcoming(entry: EntryRow): UpcomingRow =
        row(entry).let { UpcomingRow(it.id, it.date, it.title, it.line, it.amount, it.kind, it.icon, it.tint) }

    companion object {
        const val OPENING = "flag"
        const val CONTACT = "user"
        const val SEVERAL = "layers"
        const val TRANSFER = "arrow-left-right"
        const val UNCATEGORISED = "circle-dashed"
        private const val STOCK_OPENING_NOTE = "Initial account balance"
    }
}
