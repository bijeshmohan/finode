package app.finode.entry

import app.finode.api.EntryRow
import java.math.BigDecimal

// Several accounts on one side of an entry (2026-12-15, the owner's choice): a salary paid into the bank and EPF, a
// bill paid from the bank and a fixed deposit. Chosen with Select in the account picker (or by touching and holding
// an account); each account has its own amount (the last one takes the rest) and may post on its own day. The
// server checks that the sides add up.

/** One account of a side with several, as typed. */
data class AccountShare(val account: String, val amount: String = "", val postsOn: String? = null)

private fun number(text: String): BigDecimal = text.toBigDecimalOrNull() ?: BigDecimal.ZERO

private fun plain(value: BigDecimal): String = if (value.signum() == 0) "0" else value.stripTrailingZeros().toPlainString()

/** What the last account takes: the total less what the others were given ("0" or below when they take it all). */
fun restOf(total: String, shares: List<AccountShare>): String =
    plain(shares.dropLast(1).fold(number(total)) { left, share -> left - number(share.amount) })

/** Each account's amount as it is sent: what was typed, the last one the rest. */
fun shareAmounts(total: String, shares: List<AccountShare>): List<String> =
    shares.mapIndexed { index, share -> if (index == shares.lastIndex) restOf(total, shares) else share.amount }

/** The rows of an entry whose [side] ("credit" or "debit") holds several accounts and whose other side is one line of
 * the whole amount ([other]: an account, a category, or none for a line that waits to be categorised). [names] gives
 * an account's name for the messages. */
fun severalDraft(total: String, side: String, shares: List<AccountShare>, other: String?, names: (String) -> String): Draft {
    if (total.isEmpty() || number(total).signum() == 0) return Draft.Missing("Enter an amount")
    shares.dropLast(1).firstOrNull { number(it.amount).signum() <= 0 }?.let {
        return Draft.Missing("Say how much goes to ${names(it.account)}")
    }
    if (number(restOf(total, shares)).signum() <= 0) return Draft.Missing("The accounts take more than the amount")
    val mine = shares.zip(shareAmounts(total, shares)) { share, amount ->
        EntryRow(share.account, side, amount, postedOn = share.postsOn)
    }
    val theirs = EntryRow(other, if (side == "credit") "debit" else "credit", total)
    return Draft.Ready(if (side == "credit") mine + theirs else listOf(theirs) + mine)
}
