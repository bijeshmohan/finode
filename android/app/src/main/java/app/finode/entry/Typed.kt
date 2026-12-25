package app.finode.entry

import app.finode.money.cleanAmount

/** The tags typed in one box, parted by commas: trimmed, empty ones dropped, each once (the server cleans them too). */
fun tagsOf(text: String): List<String> {
    val seen = mutableSetOf<String>()
    return text.split(",").map { it.trim() }.filter { it.isNotEmpty() && seen.add(it.lowercase()) }
}

private const val LONGEST_AMOUNT = 13

/** The amount after a change on the number pad: digits and one point, at most two places. One too long to be real stays
 * as it was. A pad whose point is a comma types one at the end, where no comma of the grouping ever stands. */
fun typedInto(before: String, typed: String): String = cleanAmount(if (typed.endsWith(",")) typed.dropLast(1) + "." else typed, 2).takeIf { it.length <= LONGEST_AMOUNT } ?: before
