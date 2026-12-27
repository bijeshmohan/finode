package app.finode.data.books

import app.finode.data.api.ProfileUpdate
import java.math.BigDecimal

/** Where books that only this phone has stand: they follow no server's run of revisions. */
internal const val OWN = "own"

/** New books, as the server makes them for someone who signs up (`AccountService.ensure_roots`, `SYSTEM_ENVELOPES`). */
internal fun newBooks(currency: String): Rows {
    val roots = listOf("Assets", "Liabilities", "Equity", "Income", "Expenses").associateWith {
        AccountRow(id = newId(), name = it, details = "System root account for $it")
    }
    val types = TYPE_NAMES.map { (type, name) ->
        val root = roots.getValue(if (type.startsWith("assets.")) "Assets" else "Liabilities")
        AccountRow(id = newId(), name = name, details = "Your $name accounts", parentId = root.id, systemKey = type)
    }
    val envelopes = listOf(
        Triple("inflow", "Inflow", "Money that came into the budget"),
        Triple("unallocated", "Unallocated", "Money not in an envelope yet"),
        Triple("outflow", "Outflow", "Money that left the budget"),
        Triple("credit", "Credit Dues", "Money kept for what you owe on credit"),
    ).map { (key, name, says) -> EnvelopeRow(id = newId(), name = name, details = says, systemKey = key) }
    return Rows(ProfileRow(currency = currency), accounts = roots.values + types, envelopes = envelopes)
}

/** Whether the person has put anything in the books yet. */
internal fun Rows.begun(): Boolean {
    val categories = accounts.filter { it.parentId == null && it.name in CATEGORY_ROOTS }.map { it.id }
    return entries.isNotEmpty() || moves.isNotEmpty() || contacts.isNotEmpty() || envelopes.any { it.systemKey == null } ||
        accounts.any { it.type != null || it.parentId in categories }
}

/** How much is in some books, for the person to tell two apart. */
data class BooksSize(val accounts: Int, val entries: Int)

internal fun Rows.size(): BooksSize? =
    if (begun()) BooksSize(accounts.count { it.type != null && it.systemKey == null && it.contactId == null }, entries.size) else null

/** What the books say, without the names their rows go by: the same for books restored from each other's backup. */
internal fun Rows.likeness(): Any {
    fun plain(amount: String) = amount.toBigDecimal().stripTrailingZeros().toPlainString()
    val names = accounts.associate { it.id to "${it.type}/${it.contactId != null}/${it.name}" }
    val lines = lines.groupBy({ it.entryId }) { "${names[it.accountId]} ${it.side} ${plain(it.amount)}" }
    val legs = legs.groupBy({ it.envelopeId }) { it.amount.toBigDecimal() }
    return listOf(
        profile.currency,
        accounts.map { listOf(names[it.id], it.closedOn, it.icon) }.groupingBy { it }.eachCount(),
        entries.map { listOf(it.date, it.payee.orEmpty(), it.comment.orEmpty(), lines[it.id].orEmpty().sorted()) }.groupingBy { it }.eachCount(),
        envelopes.map { listOf(it.name, it.closedOn, plain(legs[it.id].orEmpty().fold(BigDecimal.ZERO, BigDecimal::add).toPlainString())) }.toSet(),
        contacts.map { it.name }.toSet(),
        tags.map { it.name }.toSet(),
    )
}

/** The settings once [change] is made to them (`ProfileUpdate` on the server): a blank name clears it. */
internal fun ProfileRow.with(change: ProfileUpdate): ProfileRow {
    val names = listOf(change.firstName, change.lastName).map { it?.trim() }
    if (names.any { (it?.length ?: 0) > NAME_LENGTH }) throw Refused("a name can have at most $NAME_LENGTH letters!")
    return copy(
        firstName = names[0]?.ifEmpty { null } ?: firstName.takeIf { names[0] == null },
        lastName = names[1]?.ifEmpty { null } ?: lastName.takeIf { names[1] == null },
        currency = change.currency ?: currency,
        accountTypeOrder = change.accountTypeOrder?.joinToString(",") ?: accountTypeOrder,
    )
}

private const val NAME_LENGTH = 40
