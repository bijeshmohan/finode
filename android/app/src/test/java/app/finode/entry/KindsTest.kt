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
    fun lendingToAPersonOutsideTheBudgetCarriesACategoryOnTheirLine() {
        assertEquals(null, crossingCategoryGroup(Kind.TRANSFER, "bank", "asha", groups))
        assertEquals(SPENDING, crossingCategoryGroup(Kind.TRANSFER, "bank", "asha", groups, outsidePeople = true))
        assertEquals(EARNING, crossingCategoryGroup(Kind.TRANSFER, "asha", "bank", groups, outsidePeople = true))
        assertEquals(null, crossingCategoryGroup(Kind.TRANSFER, "fund", "asha", groups, outsidePeople = true))
        val d = draft(Kind.TRANSFER, "500", "bank", "asha", "emi", groups, outsidePeople = true)
        assertEquals(
            Draft.Ready(listOf(EntryRow("bank", "credit", "500"), EntryRow("asha", "debit", "500", categoryId = "emi"))),
            d,
        )
        assertTrue(withPerson(Kind.TRANSFER, "bank", "asha", groups))
        assertTrue(!withPerson(Kind.TRANSFER, "bank", "card", groups))
    }

    @Test
    fun anExpenseIsPaidFromAnAccountAndSpentOnACategory() {
        val d = draft(Kind.EXPENSE, "30", "bank", "food", null, groups)
        assertEquals(Draft.Ready(listOf(EntryRow("bank", "credit", "30"), EntryRow("food", "debit", "30"))), d)
    }

    @Test
    fun interestAddedToALoanTakesNoCategory() {
        val d = draft(Kind.EXPENSE, "120", "home-loan", "food", null, groups)
        assertEquals(Draft.Ready(listOf(EntryRow("home-loan", "credit", "120"), EntryRow(null, "debit", "120"))), d)
    }

    @Test
    fun moneyGoingOutOfTheBudgetCarriesASpendingCategoryOnTheOutsideLine() {
        assertEquals(SPENDING, crossingCategoryGroup(Kind.TRANSFER, "bank", "home-loan", groups))
        val d = draft(Kind.TRANSFER, "500", "bank", "home-loan", "emi", groups)
        assertEquals(
            Draft.Ready(listOf(EntryRow("bank", "credit", "500"), EntryRow("home-loan", "debit", "500", "emi"))),
            d,
        )
    }

    @Test
    fun moneyComingBackCarriesAnEarningCategoryOnTheOutsideLine() {
        assertEquals(EARNING, crossingCategoryGroup(Kind.TRANSFER, "fund", "bank", groups))
        val d = draft(Kind.TRANSFER, "500", "fund", "bank", "redeemed", groups)
        assertEquals(
            Draft.Ready(listOf(EntryRow("fund", "credit", "500", "redeemed"), EntryRow("bank", "debit", "500"))),
            d,
        )
    }

    @Test
    fun aTransferInsideTheBudgetNeedsNoCategory() {
        assertEquals(null, crossingCategoryGroup(Kind.TRANSFER, "bank", "card", groups))
        assertTrue(draft(Kind.TRANSFER, "5", "bank", "card", null, groups) is Draft.Ready)
    }

    @Test
    fun anExpenseOrAnIncomeCanBeSavedWithoutACategory() {
        assertEquals(
            Draft.Ready(listOf(EntryRow("bank", "credit", "30"), EntryRow(null, "debit", "30"))),
            draft(Kind.EXPENSE, "30", "bank", null, null, groups),
        )
        assertEquals(
            Draft.Ready(listOf(EntryRow(null, "credit", "30"), EntryRow("bank", "debit", "30"))),
            draft(Kind.INCOME, "30", null, "bank", null, groups),
        )
    }

    @Test
    fun whatIsMissingIsNamed() {
        assertEquals(Draft.Missing("Enter an amount"), draft(Kind.EXPENSE, "0.00", "bank", "food", null, groups))
        assertEquals(Draft.Missing("Say what it was for"), draft(Kind.TRANSFER, "5", "bank", "fund", null, groups))
        // The Add page asks no category (2026-12-15): the fund's line waits on Budgets instead.
        assertEquals(
            Draft.Ready(listOf(EntryRow("bank", "credit", "5"), EntryRow("fund", "debit", "5"))),
            draft(Kind.TRANSFER, "5", "bank", "fund", null, groups, askCrossing = false),
        )
    }
}
