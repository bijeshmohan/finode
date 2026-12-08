package app.finode.entry

import app.finode.api.EntryFormView
import app.finode.api.FormRow
import org.junit.Assert.assertEquals
import org.junit.Test

class EditTest {
    private fun form(kind: String, from: List<FormRow>, to: List<FormRow>, total: String? = null, mode: String = "simple", person: String? = null) =
        EntryFormView("2026-12-08", emptyList(), editing = true, kind = kind, total = total, fromRows = from, toRows = to, mode = mode, personPage = person)

    @Test
    fun anExpenseStartsWithItsAccountCategoryAndAmount() {
        val start = editStart(form("expense", listOf(FormRow("bank", "120.00000000")), listOf(FormRow("food", "120.00000000")), total = "120.00000000"))
        assertEquals(EditStart.Ready(Kind.EXPENSE, "120.00", "bank", "food", null, null), start)
    }

    @Test
    fun aTransferIntoALoanKeepsItsCategory() {
        val start = editStart(form("transfer", listOf(FormRow("bank", "500")), listOf(FormRow("loan", "500", "emi"))))
        assertEquals(EditStart.Ready(Kind.TRANSFER, "500", "bank", "loan", "emi", null), start)
    }

    @Test
    fun aSplitExpenseStartsAsLines() {
        val start = editStart(form("expense", listOf(FormRow("bank", "100")), listOf(FormRow("food", "60"), FormRow("fuel", "40")), total = "100"))
        assertEquals(EditStart.Ready(Kind.EXPENSE, "100", "bank", null, null, listOf(SplitLine("food", "60"), SplitLine("fuel", "40"))), start)
    }

    @Test
    fun sharedPersonAndGeneralEntriesAreEditedElsewhere() {
        assertEquals(EditStart.Elsewhere("person"), editStart(form("transfer", emptyList(), emptyList(), person = "asha")))
        assertEquals(EditStart.Elsewhere("shared"), editStart(form("expense", emptyList(), emptyList(), mode = "split")))
        assertEquals(EditStart.Elsewhere("other"), editStart(form("other", listOf(FormRow("a")), listOf(FormRow("b")))))
    }

    @Test
    fun payingABillStartsAsATransferToTheCardWithTheBill() {
        val start = newStart(form("transfer", emptyList(), listOf(FormRow("card", "4500.00000000")), total = "4500.00000000"))
        assertEquals(EditStart.Ready(Kind.TRANSFER, "4500.00", null, "card", null, null), start)
    }

    @Test
    fun aBlankFormHasNoStart() {
        assertEquals(null, newStart(form("expense", emptyList(), emptyList())))
    }
}
