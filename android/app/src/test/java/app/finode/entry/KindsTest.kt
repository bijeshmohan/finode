package app.finode.entry

import app.finode.api.EntryRow
import app.finode.api.PickGroup
import app.finode.api.PickOption
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class KindsTest {
    private fun group(title: String, vararg ids: String) = PickGroup(title, ids.map { PickOption(it, it) })

    private val groups = listOf(
        group("Cash", "bank"),
        group("Credit", "card"),
        group("Reserve", "fund"),
        group("Loan", "home-loan"),
        group("Income", "salary", "redeemed"),
        group("Expenses", "food", "emi"),
        group("People", "asha"),
    )

    @Test
    fun moneyCrossingTheBudgetsEdgeTakesNoCategory() {
        assertEquals(
            Draft.Ready(listOf(EntryRow("bank", "credit", "500"), EntryRow("home-loan", "debit", "500"))),
            draft(Kind.TRANSFER, "500", "bank", "home-loan", groups),
        )
        assertEquals(
            Draft.Ready(listOf(EntryRow("bank", "credit", "500"), EntryRow("asha", "debit", "500"))),
            draft(Kind.TRANSFER, "500", "bank", "asha", groups),
        )
        assertTrue(withPerson(Kind.TRANSFER, "bank", "asha", groups))
        assertTrue(!withPerson(Kind.TRANSFER, "bank", "card", groups))
    }

    @Test
    fun anExpenseIsPaidFromAnAccountAndSpentOnACategory() {
        val d = draft(Kind.EXPENSE, "30", "bank", "food", groups)
        assertEquals(Draft.Ready(listOf(EntryRow("bank", "credit", "30"), EntryRow("food", "debit", "30"))), d)
    }

    @Test
    fun interestAddedToALoanTakesNoCategory() {
        val d = draft(Kind.EXPENSE, "120", "home-loan", "food", groups)
        assertEquals(Draft.Ready(listOf(EntryRow("home-loan", "credit", "120"), EntryRow(null, "debit", "120"))), d)
    }

    @Test
    fun aTransferInsideTheBudgetNeedsNoCategory() {
        assertTrue(draft(Kind.TRANSFER, "5", "bank", "card", groups) is Draft.Ready)
    }

    @Test
    fun anExpenseOrAnIncomeCanBeSavedWithoutACategory() {
        assertEquals(
            Draft.Ready(listOf(EntryRow("bank", "credit", "30"), EntryRow(null, "debit", "30"))),
            draft(Kind.EXPENSE, "30", "bank", null, groups),
        )
        assertEquals(
            Draft.Ready(listOf(EntryRow(null, "credit", "30"), EntryRow("bank", "debit", "30"))),
            draft(Kind.INCOME, "30", null, "bank", groups),
        )
    }

    @Test
    fun whatIsMissingIsNamed() {
        assertEquals(Draft.Missing("Enter an amount"), draft(Kind.EXPENSE, "0.00", "bank", "food", groups))
    }
}
