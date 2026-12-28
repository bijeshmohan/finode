package app.finode.data.books

import app.finode.data.api.ActivityRow
import app.finode.data.api.OpenRow
import app.finode.data.api.ContactsView
import app.finode.data.api.ContactEntryView
import app.finode.data.api.ContactRowRead
import app.finode.data.api.ContactView
import app.finode.data.api.ShowChoice
import app.finode.money.formatMoney
import app.finode.money.groupingFor
import app.finode.money.monthName
import java.math.BigDecimal

/** Contacts: the list, a contact's page and an entry done with them (services/pages/contacts_view.py, services/contacts/contact.py and
 * services/contacts/contact_summary.py). What is owed counts entries dated ahead too. */
class ContactsPages(private val ledger: Ledger) {
    /** What a person owes and is owed, inside the budget and outside it. */
    internal inner class Contact(val contact: ContactRow) {
        private val accounts = accountsOf[contact.id].orEmpty().associate { it.type to ledger.balance(it.id, LAST_DAY) }
        val receivable = accounts["assets.cash"] ?: ZERO
        val payable = accounts["liabilities.cards"] ?: ZERO
        val receivableOutside = accounts["assets.investment"] ?: ZERO
        val payableOutside = accounts["liabilities.loan"] ?: ZERO
        val owesYou = receivable + receivableOutside
        val youOwe = payable + payableOutside
        val net: BigDecimal = owesYou - youOwe
        val archived = contact.archivedAt != null
        val last: String? = dealingsWith[contact.id].orEmpty().mapNotNull { ledger.entriesById[it.entryId]?.date }.maxOrNull()

        fun owes() = receivable.signum() > 0 || receivableOutside.signum() > 0
        fun isOwed() = payable.signum() > 0 || payableOutside.signum() > 0
        fun square() = listOf(receivable, payable, receivableOutside, payableOutside).all { it.signum() == 0 }
    }

    internal fun contact(contact: ContactRow) = Contact(contact)

    private val accountsOf = ledger.accounts.values.filter { it.contactId != null }.groupBy { it.contactId }
    private val dealingsWith = ledger.dealings.groupBy { it.contactId }

    private fun sub(p: Contact): String = when {
        p.archived -> "Archived"
        p.last == null -> "Nothing yet"
        p.square() -> "Settled up"
        p.net.signum() == 0 -> "Even · ${formatMoney(p.owesYou.toPlainString(), groupingFor(ledger.profile.currency))} each way"
        else -> "Last ${p.last.substring(8).trimStart('0')} ${monthName(p.last).take(3)}"
    }

    fun contacts(show: String): ContactsView {
        val shown = show.takeIf { it in SHOWS || it == "archived" } ?: "all"
        val everyone = ledger.contacts.values.map(::Contact).sortedBy { it.contact.name.lowercase() }
        val (archived, live) = everyone.partition { it.archived }
        val chosen = when (shown) {
            "archived" -> archived
            "owed" -> live.filter { it.owes() }
            "owe" -> live.filter { it.isOwed() }
            else -> live
        }
        val owed = live.fold(ZERO) { sum, p -> sum + p.owesYou }
        val owe = live.fold(ZERO) { sum, p -> sum + p.youOwe }
        return ContactsView(
            label = when {
                owed.signum() == 0 && owe.signum() == 0 -> "Everything is settled"
                owed >= owe -> "Owed to you"
                else -> "You owe"
            },
            difference = (owed - owe).abs().toPlainString(),
            rows = chosen.map { ContactRowRead(it.contact.id, it.contact.name, it.net.toPlainString(), sub(it)) },
            show = shown,
            shows = SHOWS.map { (key, name) -> ShowChoice(key, name) },
            hasArchived = archived.isNotEmpty(),
            everyone = live.isNotEmpty(),
        )
    }

    /** An entry done with a contact. */
    private class Done(
        val entry: EntryRow,
        val purpose: String,
        val received: Boolean,
        val amount: BigDecimal,
        val said: String?,
        val outside: Boolean,
    )

    private fun done(dealing: DealingRow): Done? {
        val entry = ledger.entriesById[dealing.entryId] ?: return null
        val lines = ledger.linesOf(entry.id)
        val received = dealing.direction == "received"
        val amount = when (dealing.purpose) {
            "expense" -> ledger.sharesOf(entry.id).firstOrNull { it.contactId == dealing.contactId }?.let { BigDecimal(it.amount) } ?: ZERO
            // The part that is theirs, or what they received for the owner.
            "income" -> ledger.obligations.filter { it.entryId == entry.id && it.contactId == dealing.contactId }
                .fold(ZERO) { sum, o -> sum + BigDecimal(o.amount) }
            else -> lines.filter { it.debit == received }.sum()
        }
        return Done(
            entry = entry,
            purpose = dealing.purpose,
            received = received,
            amount = amount,
            said = if (dealing.purpose in SHARED) entry.payee else entry.comment,
            outside = lines.any { line ->
                val account = ledger.accounts[line.accountId]
                account?.contactId != null && account.type !in BUDGET_TYPES
            },
        )
    }

    private fun title(done: Done): String = when (done.purpose) {
        "income" -> done.said?.ifEmpty { null } ?: "Shared income"
        "expense" -> done.said?.ifEmpty { null } ?: "Shared expense"
        "settlement" -> if (done.received) "Paid back" else "You paid back"
        "forgiven" -> if (done.received) "Let off" else "Forgiven"
        "gift" -> "Gift"
        "netoff" -> "Evened out"
        else -> SOURCE_NAMES[done.purpose] ?: done.purpose
    }

    private fun detail(done: Done): String? = when (done.purpose) {
        "expense" -> "their share"
        "income" -> if (done.received) "their part" else "received for you"
        else -> done.said?.ifEmpty { null }
    }

    private fun settled(o: ObligationRow): BigDecimal =
        ledger.settlementsOf[o.id].orEmpty().fold(ZERO) { sum, s -> sum + BigDecimal(s.amount) }

    fun contact(contactId: String): ContactView? {
        val p = Contact(ledger.contacts[contactId] ?: return null)
        // Owed both ways at once: each open row then says which way.
        val bothWays = p.owesYou.signum() != 0 && p.youOwe.signum() != 0
        val open = ledger.obligations.filter { it.contactId == contactId }.mapNotNull { o ->
            val entry = ledger.entriesById[o.entryId]
            val settled = settled(o)
            val left = BigDecimal(o.amount) - settled
            if (left.signum() <= 0) return@mapNotNull null
            val receivable = o.direction == "receivable"
            val said = if (o.sourceType == "shared_expense" || o.sourceType == "shared_income") entry?.payee else entry?.comment
            o.id to OpenRow(
                transactionId = o.entryId,
                name = said?.ifEmpty { null } ?: SOURCE_NAMES[o.sourceType] ?: "Shared expense",
                date = entry?.date ?: o.created.take(10),
                who = (if (receivable) "they owe you" else "you owe them").takeIf { bothWays },
                settled = settled.takeIf { it.signum() > 0 }?.toPlainString(),
                original = o.amount,
                outstanding = left.toPlainString(),
                receivable = receivable,
                outside = o.outside,
            )
        }.sortedWith(compareBy({ it.second.date }, { it.first })).map { it.second }
        val activity = dealingsWith[contactId].orEmpty().mapNotNull(::done)
            .sortedWith(compareByDescending<Done> { it.entry.date }.thenByDescending { it.entry.id })
        return ContactView(
            id = p.contact.id,
            name = p.contact.name,
            net = p.net.toPlainString(),
            activity = activity.take(ACTIVITY_SHOWN).map {
                ActivityRow(
                    transactionId = it.entry.id,
                    title = title(it),
                    date = it.entry.date,
                    sub = detail(it),
                    amount = it.amount.toPlainString(),
                    income = it.received && (it.purpose == "settlement" || it.purpose == "gift"),
                    outside = it.outside,
                )
            },
            phone = p.contact.phone,
            email = p.contact.email,
            notes = p.contact.notes,
            archived = p.archived,
            receivable = p.receivable.toPlainString(),
            payable = p.payable.toPlainString(),
            receivableOutside = p.receivableOutside.toPlainString(),
            payableOutside = p.payableOutside.toPlainString(),
            insideNet = (p.receivable - p.payable).toPlainString(),
            outsideNet = (p.receivableOutside - p.payableOutside).toPlainString(),
            open = open,
            moreActivity = maxOf(0, activity.size - ACTIVITY_SHOWN),
        )
    }

    /** One entry done with a contact, as its sheet shows it; null when it is not theirs. */
    fun entry(contactId: String, entryId: String): ContactEntryView? {
        val name = ledger.contacts[contactId]?.name ?: return null
        val done = dealingsWith[contactId].orEmpty().firstOrNull { it.entryId == entryId }?.let(::done) ?: return null
        return ContactEntryView(
            transactionId = entryId,
            title = title(done),
            date = done.entry.date,
            amount = done.amount.toPlainString(),
            notes = notes(done, name),
            canEdit = done.purpose == "opening",
            canReverse = done.purpose != "netoff",
        )
    }

    private fun notes(done: Done, name: String): List<String> = listOfNotNull(
        done.said?.ifEmpty { null }?.takeUnless { done.purpose in SHARED },
        when (done.purpose) {
            "expense" -> "$name's share of the bill."
            "income" ->
                if (done.received) "$name's part of what came in: you hold it for them." else "What $name received for you."
            "forgiven" ->
                if (done.received) {
                    "$name let you off what you owed: it counts as earning in its category."
                } else {
                    "You let go of what $name owed you: it counts as spending in its category."
                }
            else -> null
        },
        "Outside the budget: it does not count in Unallocated.".takeIf { done.outside },
        "What each owed the other was cleared against each other. It goes by itself if one of them is undone."
            .takeIf { done.purpose == "netoff" },
    )

    private companion object {
        const val LAST_DAY = "2999-12-31"
        const val ACTIVITY_SHOWN = 30
        val SHARED = setOf("expense", "income")
        val SHOWS = linkedMapOf("all" to "All", "owed" to "Owe you", "owe" to "You owe")
        val SOURCE_NAMES = mapOf("loan" to "Loan", "borrowing" to "Borrowed", "advance" to "Advance", "opening" to "Opening balance")
    }
}
