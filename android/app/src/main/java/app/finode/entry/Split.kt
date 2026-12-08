package app.finode.entry

import app.finode.api.EntryRow
import java.math.BigDecimal

// An expense split across several categories: one line out of the account, one line per category. The only sum the
// app works out itself is what is still to allocate (as the web app's lib/split.ts); the server checks the rest.

/** One category line of a split, as typed. */
data class SplitLine(val category: String? = null, val amount: String = "")

private fun decimal(text: String): BigDecimal = text.toBigDecimalOrNull() ?: BigDecimal.ZERO

/** The total less what the lines take so far, as a plain decimal ("0" when all of it is allocated; below zero when
 * the lines take more than the total). */
fun leftToAllocate(total: String, lines: List<SplitLine>): String {
    val left = lines.fold(decimal(total)) { acc, line -> acc - decimal(line.amount) }
    return if (left.signum() == 0) "0" else left.stripTrailingZeros().toPlainString()
}

fun splitDraft(total: String, from: String?, lines: List<SplitLine>): Draft {
    if (total.isEmpty() || decimal(total).signum() == 0) return Draft.Missing("Enter an amount")
    if (from == null) return Draft.Missing("Choose where it was paid from")
    val used = lines.filter { it.amount.isNotEmpty() && decimal(it.amount).signum() != 0 }
    if (used.size < 2) return Draft.Missing("Give at least two categories an amount")
    if (used.any { it.category == null }) return Draft.Missing("Choose a category for each line")
    val left = decimal(leftToAllocate(total, lines))
    if (left.signum() > 0) return Draft.Missing("Allocate the rest of the amount")
    if (left.signum() < 0) return Draft.Missing("The lines add up to more than the amount")
    return Draft.Ready(listOf(EntryRow(from, "credit", total)) + used.map { EntryRow(it.category, "debit", it.amount) })
}
