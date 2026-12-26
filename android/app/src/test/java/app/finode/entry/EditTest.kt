package app.finode.entry

import app.finode.data.api.EntryFormView
import app.finode.data.api.EnvelopePartBody
import app.finode.data.api.FormRow
import app.finode.data.api.PickOption
import org.junit.Assert.assertEquals
import org.junit.Test

class EditTest {
    private fun form(
        kind: String,
        from: List<FormRow>,
        to: List<FormRow>,
        total: String? = null,
        mode: String = "simple",
        person: String? = null,
        envelopes: List<EnvelopePartBody> = emptyList(),
    ) = EntryFormView(
        "2026-12-08", CARD_GROUPS, kind = kind, total = total, fromRows = from, toRows = to, mode = mode, personPage = person,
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
                    envelopes = listOf(EnvelopePartBody("fun", "120.00")),
                ),
            ),
        )
    }

    @Test
    fun aSplitKeepsItsAmountsAndTheLastFollowsTheTotal() {
        assertEquals(
            EntryCard(total = "100", from = listOf(row("bank")), to = listOf(row("food", "60"), row("emi")), envelopes = listOf(row("fun", "30.50"))),
            ready(
                form(
                    "expense", listOf(FormRow("bank", "100")), listOf(FormRow("food", "60"), FormRow("emi", "40")), total = "100",
                    envelopes = listOf(EnvelopePartBody("fun", "30.50")),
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
    fun sharedPersonAndGeneralEntriesAreEditedElsewhere() {
        assertEquals(EditStart.Elsewhere("person"), editStart(form("transfer", emptyList(), emptyList(), person = "asha")))
        assertEquals(EditStart.Elsewhere("shared"), editStart(form("expense", emptyList(), emptyList(), mode = "split")))
        assertEquals(EditStart.Elsewhere("other"), editStart(form("other", listOf(FormRow("a")), listOf(FormRow("b")))))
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
