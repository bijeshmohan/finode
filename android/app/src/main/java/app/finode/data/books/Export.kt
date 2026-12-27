package app.finode.data.books

import java.math.BigDecimal
import java.math.RoundingMode
import java.time.LocalDate

/** The books as files other programs read: a spreadsheet's CSV and a ledger journal, the same as the server's
 * (backend/finode/services/data/data.py, backend/finode/ledger/write.py). */
internal class Export(private val ledger: Ledger, private val today: LocalDate) {
    private val rows = ledger.rows
    private val lines = rows.lines.sortedWith(compareBy({ !it.debit }, { it.created }, { it.id })).groupBy { it.entryId }
    private val entries = rows.entries.sortedWith(compareBy({ it.date }, { it.created }, { it.id }))
    private val tags = rows.tags.associate { it.id to it.name }.let { names ->
        rows.entryTags.groupBy({ it.entryId }, { names.getValue(it.tagId) }).mapValues { (_, on) -> on.sorted() }
    }

    /** An account's names from its root down, each as one part of a journal's path. */
    private val paths = ledger.accounts.values.associate { account ->
        account.id to generateSequence(account) { it.parentId?.let(ledger.accounts::get) }.toList().asReversed()
            .joinToString(":") { oneLine(it.name.replace(":", "-")) }
    }

    /** A byte order mark comes first: it makes Excel read the file as UTF-8. */
    fun csv(): String = buildString {
        append('\uFEFF')
        fun row(vararg cells: String) = append(cells.joinToString(",", transform = ::cell)).append("\r\n")
        row("date", "payee", "note", "tags", "account", "category", "debit", "credit")
        for (entry in entries) for (line in lines[entry.id].orEmpty()) {
            val account = ledger.accounts.getValue(line.accountId)
            val amount = plain(line.amount)
            row(
                entry.date, noFormula(entry.payee), noFormula(entry.comment), tags[entry.id].orEmpty().joinToString(", "), paths.getValue(account.id),
                if (ledger.isCategory(account)) account.name else "", if (line.debit) amount else "", if (line.debit) "" else amount,
            )
        }
    }

    fun journal(): String {
        val out = mutableListOf("; finode export, $today", "")
        val named = ledger.accounts.values.filter { it.parentId != null && it.systemKey == null }
        val (categories, accounts) = named.partition(ledger::isCategory)
        for (account in accounts.sortedBy { paths[it.id] }) {
            out += "account ${paths[account.id]}" + (TYPE_NAMES[account.type]?.let { "  ; kind: $it" } ?: "")
            if (!account.details.isNullOrEmpty()) out += "    note ${oneLine(account.details)}"
        }
        for (category in categories.sortedWith(compareBy({ ledger.root(it.id) }, { it.name }))) {
            out += "account ${paths[category.id]}" + (category.icon?.let { "  ; icon: $it" } ?: "")
        }
        if (named.isNotEmpty()) out += ""
        for (entry in entries) {
            val on = lines[entry.id].orEmpty()
            if (on.size < 2) continue
            // A ';' after a space would start a comment when the file is read back.
            out += "${entry.date} ${oneLine(entry.payee.orEmpty()).replace(Regex("\\s;"), " ,")}".trimEnd()
            val notes = listOfNotNull(entry.comment, tags[entry.id]?.let { "tags: ${it.joinToString(", ")}" })
            notes.map(::oneLine).filter { it.isNotEmpty() }.forEach { out += "    ; $it" }
            val width = on.maxOf { paths.getValue(it.accountId).length }
            for (line in on) {
                val amount = BigDecimal(line.amount).let { if (line.debit) it else it.negate() }.setScale(2, RoundingMode.HALF_EVEN).toPlainString()
                val posted = line.postedOn?.takeIf { it != entry.date }?.let { "  ; posted: $it" }.orEmpty()
                out += "    ${paths.getValue(line.accountId).padEnd(width)}  ${amount.padStart(12)}$posted"
            }
            out += ""
        }
        return out.joinToString("\n")
    }

    /** At least two decimals, and every one that says something. */
    private fun plain(amount: String) = BigDecimal(amount).stripTrailingZeros().let { it.setScale(maxOf(2, it.scale())) }.toPlainString()

    private fun oneLine(text: String) = text.replace(Regex("\\s+"), " ").trim()

    private fun cell(text: String) = if (text.any { it in ",\"\r\n" }) "\"${text.replace("\"", "\"\"")}\"" else text

    /** A spreadsheet would run a text that begins like a formula. */
    private fun noFormula(text: String?) = text.orEmpty().let { if (it.take(1) in listOf("=", "+", "-", "@")) "'$it" else it }
}
