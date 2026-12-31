package app.finode.ui.transactions

import app.finode.ui.app.Journey
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Test

/** The list of transactions: months, filters, tags, and as many rows as there are. */
class ListsJourneyTest : Journey() {
    private fun ago(months: Long) = LocalDate.parse(read { day() }).minusMonths(months)
    private fun LocalDate.said() = format(DateTimeFormatter.ofPattern("MMMM yyyy", Locale.UK))

    @Test
    fun `a filter of each kind narrows the list, and comes off`() {
        household {
            spend("Taj", "900", tags = listOf("treat"))
            spend("Shell", "300", from = "Wallet", on = "Fuel")
        }
        start()
        tap("Transactions")
        tap("Filter")
        type("Search", "nothing like it")
        shows("No match for “nothing like it”.")
        type("Search", "")
        tap("HDFC", part = true)
        tap("Category")
        tap("Dining", part = true)
        tap("Merchant")
        tap("Taj", part = true)
        tap("Tag")
        tap("treat", part = true)
        shows("Chosen")
        tap("Show results")
        gone("Shell", part = true)
        for (what in listOf("Account", "Category", "Merchant", "Tag")) {
            tap("Clear $what")
            // The list is read again under the finger: one row at a time.
            gone("$what: ", part = true)
        }
        shows("Shell", part = true)
        tap("Filter")
        tap("Wallet", part = true)
        tap("Wallet", part = true)
        tap("Wallet", part = true)
        tap("Merchant")
        tap("Taj", part = true)
        tap("Show results")
        shows("Nothing matches in", part = true)
        tap("Clear filters")
        shows("Shell", part = true)
        tap("Filter")
        tap("Clear all")
        shows("Shell", part = true)
    }

    @Test
    fun `a month with nothing leads to one that has something`() {
        household { spend("Old", "10", date = ago(2).toString()) }
        start()
        tap("Transactions")
        tap(ago(1).said(), part = true)
        shows("The last one before it was on", part = true)
        tap("Go to", part = true)
        shows("Old", part = true)
        tap(ago(3).said(), part = true)
        shows("Your first transaction was on", part = true)
    }

    @Test
    fun `a long month is read as it is scrolled`() {
        household { repeat(70) { spend("Tea $it", "${it + 1}") } }
        start()
        tap("Transactions")
        shows("Tea 69", part = true)
        shows("Tea 0", part = true)
        tap("Accounts")
        tap("HDFC", part = true)
        shows("Tea 0", part = true)
    }

    @Test
    fun `a tag is renamed, merged and deleted from its page`() {
        household {
            spend("Taj", "900", tags = listOf("treat"))
            spend("Shell", "300", on = "Fuel", tags = listOf("trip"), date = ago(1).toString())
        }
        start()
        tap("Menu")
        tap("Tags")
        tap("treat", part = true)
        tap("View entries")
        tap("More")
        tap("Rename or merge")
        type("Name", "9")
        tap("Rename", part = true)
        type("", "dinner out")
        tap("Rename", part = true)
        said("Tag renamed")
        shows("dinner-out")
        assertEquals(listOf("dinner-out", "trip"), read { tags() }.map { it.tag }.sorted())
        tap("More")
        tap("Filter")
        tap("Clear all")
        tap("More")
        tap("Delete tag")
        tap("Cancel")
        tap("More")
        tap("Delete tag")
        tap("Delete", part = true)
        said("Tag deleted")
        assertEquals(listOf("trip"), read { tags() }.map { it.tag })
        tap("trip", part = true)
        tap("View entries")
        tap("Go to", part = true)
        shows("Shell", part = true)
    }
}
