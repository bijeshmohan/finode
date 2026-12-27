package app.finode.data.books

import app.finode.data.api.ExpensePreview
import app.finode.data.api.ForgiveFormView
import app.finode.data.api.IncomePart
import app.finode.data.api.IncomePreview
import app.finode.data.api.OpeningFormView
import app.finode.data.api.PickGroup
import app.finode.data.api.ShareLine
import app.finode.data.api.SharePreview
import app.finode.data.api.SharePreviewAsk
import java.math.BigDecimal
import java.time.Instant
import java.time.LocalDate

/** The forms about contacts: what was owed before finode, letting a debt go, and what sharing a bill or an income would do
 * (routers/views.py). */
class ContactsForms(private val ledger: Ledger, private val today: LocalDate, private val contacts: ContactsPages, private val forms: FormPages) {
    /** Whether anything was ever done with someone: they can then only be archived. */
    fun dealtWith(contactId: String): Boolean = ledger.dealings.any { it.contactId == contactId } ||
        ledger.rows.shares.any { it.contactId == contactId } ||
        ledger.rows.lines.any { ledger.accounts[it.accountId]?.contactId == contactId }

    /** A new opening balance, or one to change; null when it is not this person's. */
    fun opening(contactId: String, entryId: String?): OpeningFormView? {
        val name = ledger.contacts[contactId]?.name ?: return null
        if (entryId == null) return OpeningFormView(name, date = today.toString())
        if (ledger.dealingsOf[entryId].orEmpty().none { it.contactId == contactId && it.purpose == "opening" }) return null
        val entry = ledger.entriesById[entryId] ?: return null
        val owed = ledger.obligations.firstOrNull { it.entryId == entryId } ?: return null
        val paid = ledger.settlementsOf[owed.id].orEmpty().fold(ZERO) { sum, s -> sum + BigDecimal(s.amount) }
        return OpeningFormView(
            contactName = name,
            editing = true,
            direction = owed.direction,
            amount = owed.amount,
            date = entry.date,
            description = entry.comment.orEmpty(),
            paid = paid.takeIf { it.signum() > 0 }?.toPlainString(),
            outside = owed.outside,
        )
    }

    /** Who owes whom on this side of the budget's edge, and the categories letting it go can count in. */
    fun forgive(contactId: String, outside: Boolean): ForgiveFormView? {
        val contact = contacts.contact(ledger.contacts[contactId] ?: return null)
        val receivable = if (outside) contact.receivableOutside else contact.receivable
        val payable = if (outside) contact.payableOutside else contact.payable
        val direction = if (receivable.signum() > 0) Dealings.RECEIVABLE else if (payable.signum() > 0) Dealings.PAYABLE else null
        val (kind, root) = if (direction == Dealings.PAYABLE) "income" to "Income" else "expense" to "Expenses"
        return ForgiveFormView(
            contactName = contact.contact.name,
            direction = direction,
            owed = (if (direction == Dealings.PAYABLE) payable else receivable.max(ZERO)).toPlainString(),
            date = today.toString(),
            categories = if (outside) emptyList() else listOf(PickGroup(root, forms.categories(kind))).filter { it.options.isNotEmpty() },
            outside = outside,
        )
    }

    /** What sharing a bill or an income would do, with nothing saved.
     *
     * @throws Refused while it can't be saved. */
    fun share(ask: SharePreviewAsk): SharePreview {
        val total = ask.total.toBigDecimalOrNull()?.takeIf { it.signum() > 0 } ?: throw Refused("amount is required!")
        val dealings = Dealings(ledger.rows, Instant.EPOCH, today.toString())
        fun name(contactId: String?) = if (contactId == null) "You" else ledger.contacts[contactId]?.name.orEmpty()
        if (ask.share.kind == "income") {
            fun parts(all: List<Pair<String, BigDecimal>>) = all.map { (id, amount) -> IncomePart(name(id), amount.money()) }
            val parts = dealings.incomeParts(ask.share, total)
            return SharePreview("income", income = IncomePreview(parts.mine.money(), parts(parts.theirs), parts(parts.received)))
        }
        val split = dealings.split(ask.share, total)
        return SharePreview(
            "expense",
            expense = ExpensePreview(
                userShare = split.first().amount.money(),
                shares = split.map { ShareLine(it.contactId == null, it.contactId, name(it.contactId), it.amount.money()) },
                othersOwe = split.drop(1).fold(ZERO) { sum, one -> sum + one.amount }.money(),
            ),
        )
    }
}
