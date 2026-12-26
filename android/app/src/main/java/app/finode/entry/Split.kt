package app.finode.entry

import java.math.BigDecimal

// An entry's categories or envelopes, split from its own page (ui/transactions/Sort.kt): what is still to allocate; the server
// checks the rest.

/** One line of a split, as typed. */
data class SplitLine(val category: String? = null, val amount: String = "")

private fun decimal(text: String): BigDecimal = text.toBigDecimalOrNull() ?: BigDecimal.ZERO

/** The total less what the lines take so far, as a plain decimal ("0" when all of it is allocated; below zero when
 * the lines take more than the total). */
fun leftToAllocate(total: String, lines: List<SplitLine>): String {
    val left = lines.fold(decimal(total)) { acc, line -> acc - decimal(line.amount) }
    return if (left.signum() == 0) "0" else left.stripTrailingZeros().toPlainString()
}
