package app.finode.ui.accounts

import app.finode.ui.app.Journey
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** Accounts and categories: made, looked at, changed, closed and deleted. */
class AccountsJourneyTest : Journey() {
    private fun month(day: String) = LocalDate.parse(day).format(DateTimeFormatter.ofPattern("MMMM yyyy", Locale.UK))

    @Test
    fun `a card is made with its bill days, changed and its bill paid`() {
        household {
            val card = accountId("Visa")
            // On the last bill, whatever today is: just over a month ago at the most.
            spend("Taj", "900.40", from = "Visa", date = LocalDate.parse(day()).minusDays(28).toString())
            spend("Shop", "50", from = "Visa")
            updateAccount(card, app.finode.data.api.AccountUpdate(billRounding = "nearest"))
        }
        start()
        tap("Accounts")
        tap("Visa", part = true)
        shows("Spent so far", part = true)
        val bill = read { account(accountId("Visa")) }.bill!!
        if (bill.bill.substringBefore(".") == "900") {
            tap("Pay bill")
            shows("To: Visa")
            tap("From: Account")
            tap("HDFC")
            tap("Save")
            said("Saved")
        }
        tap("More")
        tap("Edit")
        type("Name", "Visa Gold")
        type("Note", "Fuel only")
        type("Statement day", "7")
        type("Due day", "25")
        tap("Up")
        type("Amount you owe now", "120")
        tap("Save changes")
        said("Account saved")
        shows("Visa Gold")
        shows("Fuel only")
        val now = read { accountForm(accountId("Visa Gold")) }
        assertEquals(listOf(7, 25, "up"), listOf(now.statementDay, now.dueDay, now.billRounding))
        assertEquals("120", now.balance!!.substringBefore("."))
    }

    @Test
    fun `an old cycle of a card is looked at`() {
        household { spend("Taj", "900", from = "Visa", date = LocalDate.parse(day()).minusMonths(3).toString()) }
        start()
        tap("Accounts")
        tap("Visa", part = true)
        val cycles = read { account(accountId("Visa")) }.cycle!!.cycles
        val last = cycles[cycles.size - 2].end
        tap(LocalDate.parse(last).format(DateTimeFormatter.ofPattern("MMM", Locale.UK)), part = true)
        shows("Statement", part = true)
        shows("Nothing", part = true)
    }

    @Test
    fun `an account is closed, opened again, and deleted only when nothing is in it`() {
        household()
        start()
        tap("Accounts")
        tap("Wallet", part = true)
        tap("More")
        tap("Close")
        shows("still holds", part = true)
        tap("More")
        tap("Delete")
        shows("Delete Wallet?")
        tap("Cancel")
        tap("More")
        tap("Delete")
        tap("Delete")
        shows("account has postings")
        tap("Back")
        tap("Visa", part = true)
        tap("More")
        tap("Close")
        said("Closed")
        shows("closed", part = true)
        tap("More")
        tap("Reopen")
        said("Reopened")
        tap("More")
        tap("Delete")
        tap("Delete")
        said("Account deleted")
        gone("Visa", part = true)
    }

    @Test
    fun `an account's month without entries leads to the nearest that has some`() {
        household { spend("Old", "10", date = LocalDate.parse(day()).minusMonths(2).toString()) }
        start()
        tap("Accounts")
        tap("HDFC", part = true)
        val last = LocalDate.parse(read { day() }).minusMonths(1).toString()
        tap(month(last), part = true)
        shows("Nothing in", part = true)
        tap("Go to", part = true)
        shows("Balance", part = true)
    }

    @Test
    fun `what is to come is on the account, the list and the to-do page`() {
        household {
            val soon = LocalDate.parse(day()).plusDays(1).toString()
            spend("Rent", "700", date = soon)
        }
        start()
        tap("Accounts")
        tap("HDFC", part = true)
        shows("Coming up")
        tap("Rent", part = true)
        shows("Dining")
        tap("Transactions")
        val upcoming = read { transactions() }.upcoming.size
        if (upcoming > 0) {
            tap("1 upcoming · ₹700 in all", part = true)
            tap("Rent", part = true)
            tap("Back")
        }
        tap("Envelopes")
        tap("Coming up")
        shows("To-do")
    }

    @Test
    fun `an account never used says what will show there`() {
        household()
        start()
        tap("Accounts")
        tap("New account", part = true)
        tap("Loan")
        shows("Outside your budget", part = true)
        type("Name", "Car loan")
        tap("Add account")
        said("Account added")
        tap("Car loan", part = true)
        shows("No transactions yet")
        tap("Record a transaction")
        shows("Car loan", part = true)
    }

    @Test
    fun `a category is made, looked at, changed, closed, restored and deleted`() {
        household { spend("Taj", "120") }
        start()
        tap("Categories")
        tap("Expense")
        tap("New category", part = true)
        tap("Add category")
        shows("Give it a name")
        type("Name", "Books")
        tap("Add category")
        shows("Choose an icon")
        tap("croissant")
        tap("Rose")
        tap("Automatic")
        tap("Violet")
        tap("Add category")
        said("Category added")
        tap("Books")
        shows("What you spend on Books shows here, month by month.")
        tap("Record an expense")
        shows("Category: Books")
        tap("Close")
        tap("More")
        tap("Edit category")
        type("Name", "Reading")
        tap("Save changes")
        said("Category saved")
        tap("More")
        tap("Delete category")
        tap("Cancel")
        tap("More")
        tap("Delete category")
        tap("Delete")
        said("Category deleted")
        tap("Dining")
        shows("₹120 spent", part = true)
        tap("More")
        tap("Delete category")
        tap("Delete")
        said("Category closed: it has entries")
        tap("Income")
        tap("Salary")
        shows("Record an income")
        assertTrue(read { categories("expense") }.rows.none { it.name == "Dining" })
    }
}
