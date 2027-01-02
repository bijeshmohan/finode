package app.finode.entry

import app.finode.data.api.EntryFormView
import app.finode.data.api.EnvelopeStart
import app.finode.data.api.FormRow
import app.finode.data.api.PickOption
import app.finode.data.api.Share
import app.finode.data.api.ShareContact
import org.junit.Assert.assertEquals
import org.junit.Test

class EditTest {
    private fun form(
        kind: String,
        from: List<FormRow>,
        to: List<FormRow>,
        total: String? = null,
        mode: String = "simple",
        contact: String? = null,
        envelopes: List<EnvelopeStart> = emptyList(),
    ) = EntryFormView(
        "2026-12-08", CARD_GROUPS, kind = kind, total = total, fromRows = from, toRows = to, mode = mode, contactPage = contact,
        envelopes = listOf(PickOption("fun", "Fun", balance = "100"), PickOption("home", "Home", balance = "0")), envelopeRows = envelopes,
    )

    private fun ready(form: EntryFormView) = (editStart(form) as EditStart.Ready).card.bare()
    private fun row(choice: String, amount: String = "", postsOn: String? = null) = CardRow(choice, amount, postsOn, id = "")

    @Test
    fun anExpenseStartsWithItsAccountCategoryEnvelopeAndAmount() {
        assertEquals(
            EntryCard(total = "120", from = listOf(row("bank")), to = listOf(row("food")), envelopes = listOf(row("fun"))),
            ready(
                form(
                    "expense", listOf(FormRow("bank", "120.00000000")), listOf(FormRow("food", "120.00000000")), total = "120.00000000",
                    envelopes = listOf(EnvelopeStart("fun", "120.00")),
                ),
            ),
        )
    }

    @Test
    fun anEnvelopeTheFormWasOpenedFromTakesTheWholeAmount() {
        val card = ready(form("expense", listOf(FormRow()), listOf(FormRow()), envelopes = listOf(EnvelopeStart("fun"))))
        assertEquals(EntryCard(envelopes = listOf(row("fun"))), card)
        assertEquals("80", layOut(card.copy(total = "80", from = listOf(row("bank"))), CARD_GROUPS).rows.getValue(Part.ENVELOPES).single().value)
    }

    @Test
    fun aSplitKeepsItsAmountsAndTheLastFollowsTheTotal() {
        assertEquals(
            EntryCard(total = "100", from = listOf(row("bank")), to = listOf(row("food", "60"), row("emi")), envelopes = listOf(row("fun", "30.50"))),
            ready(
                form(
                    "expense", listOf(FormRow("bank", "100")), listOf(FormRow("food", "60"), FormRow("emi", "40")), total = "100",
                    envelopes = listOf(EnvelopeStart("fun", "30.50")),
                ),
            ),
        )
    }

    @Test
    fun aLineOnPlainExpensesWaitsForItsCategory() {
        val bank = listOf(FormRow("bank", "9"))
        assertEquals(
            EntryCard(total = "9", from = listOf(row("bank"))),
            ready(form("expense", bank, listOf(FormRow("the root", "9")), total = "9")),
        )
        assertEquals(
            EntryCard(total = "9", from = listOf(row("bank")), to = listOf(row("food", "4"))),
            ready(form("expense", bank, listOf(FormRow("food", "4"), FormRow("the root", "5")), total = "9")),
        )
    }

    @Test
    fun contactAndGeneralEntriesAreEditedElsewhere() {
        assertEquals(EditStart.Elsewhere("contact"), editStart(form("transfer", emptyList(), emptyList(), contact = "asha")))
        assertEquals(EditStart.Elsewhere("other"), editStart(form("other", listOf(FormRow("a")), listOf(FormRow("b")))))
    }

    /** Its category and envelope are of your own share, and stay as they are until the share changes. */
    @Test
    fun aSharedBillStartsWithWhoSharesItAndYourOwnShare() {
        val shared = form(
            "expense", listOf(FormRow("bank", "900.00")), listOf(FormRow("food", "200.00"), FormRow("emi", "100.00")), total = "900.00", mode = "split",
            envelopes = listOf(EnvelopeStart("fun", "300.00")),
        ).copy(expenseShare = Share("expense", method = "shares", selfValue = "1.00", contacts = listOf(ShareContact("asha", value = "2.500"))))
        val card = (editStart(shared) as EditStart.Ready).card
        assertEquals(
            EntryCard(total = "900", from = listOf(row("bank")), to = listOf(row("food", "200"), row("emi")), envelopes = listOf(row("fun"))),
            card.bare().copy(typedFor = emptyMap()),
        )
        val laid = layOut(card, CARD_GROUPS, BillShare("300.00", "600.00"))
        assertEquals(emptySet<Part>(), laid.scaled)
        assertEquals(listOf("200", "100"), laid.rows.getValue(Part.TO).map { it.value.removeSuffix(".00") })
        assertEquals(BillSplit(Method.SHARES, listOf("asha"), mapOf("asha" to "2.5"), "1"), startBill(shared))
    }

    @Test
    fun sharedIncomeStartsWithEachOnesPart() {
        val shared = form("income", listOf(FormRow()), listOf(FormRow()), total = "1000.00", mode = "split").copy(
            incomeShare = Share("income", categoryId = "salary", accountId = "bank", contacts = listOf(ShareContact("asha", theirs = "400.00"), ShareContact("ravi", received = "100.00"))),
        )
        val card = (editStart(shared) as EditStart.Ready).card
        assertEquals(listOf("salary") to listOf("bank"), card.from.map { it.choice } to card.to.map { it.choice })
        val start = startIncome(shared)
        assertEquals(listOf("asha", "ravi"), start.contacts)
        assertEquals(mapOf("asha" to "400", "ravi" to "") to mapOf("ravi" to "100"), start.parts to start.received)
    }

    @Test
    fun payingABillStartsAsATransferToTheCardWithTheBill() {
        assertEquals(
            EntryCard(Kind.TRANSFER, "4500", to = listOf(row("card"))),
            started(form("transfer", listOf(FormRow()), listOf(FormRow("card")), total = "4500.00000000")).bare(),
        )
    }

    @Test
    fun aLinePostedLaterKeepsItsDay() {
        assertEquals(
            EntryCard(total = "30", from = listOf(row("card", postsOn = "2026-12-10")), to = listOf(row("food"))),
            ready(form("expense", listOf(FormRow("card", "30", postedOn = "2026-12-10")), listOf(FormRow("food", "30", postedOn = "2026-12-08")))),
        )
    }
}
