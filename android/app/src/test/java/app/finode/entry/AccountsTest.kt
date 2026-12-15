package app.finode.entry

import app.finode.api.EntryRow
import org.junit.Assert.assertEquals
import org.junit.Test

class AccountsTest {
    private val names: (String) -> String = { it.uppercase() }

    @Test
    fun theLastAccountTakesTheRest() {
        val shares = listOf(AccountShare("bank", "88000"), AccountShare("epf"))
        assertEquals("12000", restOf("100000", shares))
        assertEquals(listOf("88000", "12000"), shareAmounts("100000", shares))
    }

    @Test
    fun incomeIntoTwoAccountsIsOneLineFromIncomeAndOneIntoEach() {
        val shares = listOf(AccountShare("bank", "88000", postsOn = "2026-12-16"), AccountShare("epf"))
        assertEquals(
            Draft.Ready(
                listOf(
                    EntryRow(null, "credit", "100000"),
                    EntryRow("bank", "debit", "88000", postedOn = "2026-12-16"),
                    EntryRow("epf", "debit", "12000"),
                ),
            ),
            severalDraft("100000", "debit", shares, null, names),
        )
    }

    @Test
    fun aBillFromTwoAccountsIsOneLineOutOfEachAndOneToExpenses() {
        val shares = listOf(AccountShare("bank", "20000"), AccountShare("fd"))
        assertEquals(
            Draft.Ready(
                listOf(
                    EntryRow("bank", "credit", "20000"),
                    EntryRow("fd", "credit", "80000"),
                    EntryRow(null, "debit", "100000"),
                ),
            ),
            severalDraft("100000", "credit", shares, null, names),
        )
    }

    @Test
    fun everyAccountButTheLastNeedsAnAmountAndSomethingMustBeLeft() {
        assertEquals(
            Draft.Missing("Say how much goes to BANK"),
            severalDraft("100", "credit", listOf(AccountShare("bank"), AccountShare("fd")), null, names),
        )
        assertEquals(
            Draft.Missing("The accounts take more than the amount"),
            severalDraft("100", "credit", listOf(AccountShare("bank", "100"), AccountShare("fd")), null, names),
        )
    }
}
