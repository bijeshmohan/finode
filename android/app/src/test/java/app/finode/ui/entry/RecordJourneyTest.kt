package app.finode.ui.entry

import androidx.compose.ui.Modifier
import androidx.compose.ui.test.junit4.StateRestorationTester
import androidx.compose.ui.test.onNodeWithContentDescription
import app.finode.data.api.NewAccount
import app.finode.money.Grouping
import app.finode.ui.app.Journey
import app.finode.ui.components.Books
import app.finode.ui.components.FinodeTheme
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** Recording and changing entries, from the + to the books. */
class RecordJourneyTest : Journey() {
    private fun add(kind: String) {
        start()
        tap("New transaction")
        chosen("Expense")
        if (kind != "Expense") tap(kind)
        chosen(kind)
    }

    /** The + tapped on a page has it filled in, and comes back to it (the owner's rule, 2027-01-02). */
    @Test
    fun `the + on an account's page has the account, which goes along to another kind`() {
        household()
        start()
        tap("Accounts")
        tap("Visa", part = true)
        tap("New transaction")
        chosen("Expense")
        shows("Account: Visa")
        tap("Income")
        shows("Account: Visa")
        tap("Transfer")
        shows("To: Visa")
        tap("Expense")
        type("Amount", "250")
        tap("Save")
        said("Saved")
        shows("Spent so far", part = true)
        assertEquals("250.00", read { newest() }.row.amount?.removePrefix("-"))
    }

    @Test
    fun `the + on a category's page has the category, an income's as an income`() {
        household()
        start()
        tap("Categories")
        tap("Fuel", part = true)
        tap("New transaction")
        chosen("Expense")
        shows("Category: Fuel")
        tap("Close")
        shows("Fuel")
        back()
        tap("Income")
        tap("Salary", part = true)
        tap("New transaction")
        chosen("Income")
        shows("Category: Salary")
    }

    @Test
    fun `the + on an envelope's page has the envelope, which takes the whole amount`() {
        household()
        start()
        tap("Food", part = true)
        tap("New transaction")
        shows("Envelope: Food", part = true)
        type("Amount", "300")
        tap("Account: Choose")
        tap("HDFC")
        shows("Envelope: Food", part = true)
        tap("Save")
        said("Saved")
        shows("₹700", part = true)
        assertEquals("700.00", read { envelopes() }.rows.first { it.name == "Food" }.balance)
    }

    @Test
    fun `the + on a tag's page has the tag, by the name it was just given too`() {
        household { spend("Taj", "900", tags = listOf("treat")) }
        start()
        tap("Menu")
        tap("Tags")
        tap("treat", part = true)
        tap("View entries")
        tap("New transaction")
        shows("Tags: treat")
        tap("Close")
        tap("More")
        tap("Rename or merge")
        type("Name", "dinner out")
        tap("Rename")
        said("Tag renamed")
        tap("New transaction")
        shows("Tags: dinner-out")
    }

    @Test
    fun `the + on a closed account's page, or an entry's, has nothing filled in`() {
        household {
            newAccount(NewAccount("Old", "assets.cash"))
            accountAction(accountId("Old"), "close")
            spend("Taj", "900")
        }
        start()
        tap("Accounts")
        tap("Load more")
        tap("Old", part = true)
        tap("New transaction")
        shows("Account: Choose")
        tap("Close")
        tap("Transactions")
        tap("Taj", part = true)
        tap("New transaction")
        shows("Account: Choose")
        tap("Close")
        shows("Taj", part = true)
    }

    @Test
    fun `the + opens an expense, and nothing but its account is asked for`() {
        household()
        start()
        tap("New transaction")
        chosen("Expense")
        type("Amount", "250")
        shows("Account: Choose")
        tap("Account: Choose")
        tap("HDFC")
        tap("Save")
        said("Saved")
        val e = read { newest() }
        assertEquals("250.00", e.row.amount)
        assertEquals(listOf("HDFC"), e.fromLines.map { it.name })
    }

    @Test
    fun `related rows stand together, from who and when to the note and the tags`() {
        household()
        add("Expense")
        fun top(name: String) = compose.onNodeWithContentDescription(name).fetchSemanticsNode().positionInRoot.y
        val order = listOf("Add a payee", "Date: Today", "Split: just me", "Account: Choose", "Category: Optional", "Envelope: Optional", "Note", "Add tags")
        val tops = order.map { top(it) }
        assertEquals("$order at $tops", tops.sorted(), tops)
        gone("More") // an expense with no account has nothing behind it
        // The note takes the tap anywhere on its card, and the payee being typed and the tags give way to it.
        tap("Add tags")
        shows("Done with tags")
        type("Note", "Lunch")
        gone("Done with tags")
        tap("Transfer")
        shows("From: Account")
        shows("To: Account")
        gone("Split: just me")
        shows("More")
    }

    @Test
    fun `the account goes along between an expense and an income`() {
        household()
        add("Expense")
        tap("Account: Choose")
        tap("Fund")
        tap("Income")
        shows("Account: Fund")
        tap("Expense")
        shows("Account: Fund")
    }

    @Test
    fun `an expense with everything on it`() {
        household()
        add("Expense")
        type("Amount", "1250.50")
        tap("Add a payee")
        type("Payee", "Taj")
        enter("Payee")
        shows("Payee: Taj")
        tap("Account: Choose")
        tap("HDFC")
        tap("Category: Optional")
        tap("Dining")
        tap("Envelope: Optional")
        shows("₹1,000 left")
        tap("Food")
        shows("₹250.50 short", part = true)
        tap("Add tags")
        tap("Find or add a tag")
        type("Find or create a tag", "2")
        shows("letter", part = true)
        type("", "date night")
        tap("Create date-night")
        type("Find or create a tag", "treat")
        enter("")
        tap("date-night")
        gone("Create date-night")
        tap("Close the search")
        tap("Done with tags")
        shows("Tags: treat")
        type("Note", "Anniversary")
        enter("Note")
        tap("Save")
        said("Saved")
        val e = read { newest() }
        assertEquals("Taj", e.row.title)
        assertEquals("1250.50", e.row.amount.take(7))
        assertEquals(listOf("treat"), e.tags)
        assertEquals("Anniversary", e.comment)
        assertEquals(listOf("Dining"), e.categories!!.parts.map { it.name })
        assertEquals(listOf("Food"), e.envelopes!!.parts.map { it.name })
        assertEquals(listOf("HDFC"), e.fromLines.map { it.name })
    }

    @Test
    fun `yen have no decimals`() {
        books("JPY") { newAccount(NewAccount("Yucho", "assets.cash", balance = "9000")) }
        add("Expense")
        type("Amount", "150.75")
        shows("150")
        tap("Account: Choose")
        tap("Yucho", part = true)
        tap("Save")
        said("Saved")
        assertEquals("150.00", read { newest() }.row.amount)
        tap("Accounts")
        tap("Yucho", part = true)
        tap("More")
        tap("Edit")
        type("Balance today", "8000.4")
        tap("Save changes")
        gone("Save changes")
        assertEquals("850.00", read { newest() }.row.amount)
    }

    @Test
    fun `what is missing is said, one thing at a time`() {
        household()
        add("Expense")
        tap("Save")
        shows("Enter an amount")
        type("Amount", "100")
        tap("Save")
        shows("Choose where it was paid from")
        tap("Income")
        tap("Save")
        shows("Choose where it was paid into")
        tap("Transfer")
        tap("Save")
        shows("Choose both accounts")
        tap("Close")
        shows("New transaction")
    }

    @Test
    fun `one bill paid from two accounts for two things, out of two envelopes`() {
        household()
        add("Expense")
        type("Amount", "1000")
        enter("Amount") // Next: to the account still to choose
        shows("Select")
        tap("Select")
        shows("0 selected")
        type("Search or add new", "nowhere")
        shows("No match for “nowhere”.")
        type("Search or add new", "")
        tap("HDFC")
        tap("Wallet")
        tap("Fund")
        tap("Fund")
        shows("2 selected")
        tap("Done")
        type("Amount for HDFC", "1200")
        shows("₹200 over")
        tap("Save")
        shows("Enter an amount for Wallet, or take it off")
        type("Amount for Wallet", "1")
        tap("Save")
        shows("The rows add up to 201 more than the amount")
        type("Amount for Wallet", "")
        type("Amount for HDFC", "600")
        tap("Category: Optional")
        hold("Dining")
        tap("Fuel")
        tap("Done")
        tap("Save")
        shows("Enter an amount for Dining, or take it off")
        type("Amount for Dining", "700")
        tap("Envelope: Optional")
        hold("Food")
        tap("Car")
        tap("Done")
        tap("Save")
        shows("Enter an amount for Car, or take it off")
        type("Amount for Car", "300")
        tap("Save")
        said("Saved")
        val e = read { newest() }
        assertEquals(mapOf("HDFC" to "600", "Wallet" to "400"), e.fromLines.associate { it.name to it.amount.substringBefore(".") })
        assertEquals(mapOf("Dining" to "700", "Fuel" to "300"), e.categories!!.parts.associate { it.name to it.amount.substringBefore(".") })
        assertEquals(setOf("Food", "Car"), e.envelopes!!.parts.map { it.name }.toSet())
    }

    @Test
    fun `a transfer is turned round, and a card posts it on another day`() {
        household()
        add("Transfer")
        type("Amount", "500")
        tap("From: Account")
        tap("Visa")
        tap("To: Account")
        tap("HDFC")
        tap("More")
        tap("Swap From and To")
        shows("From: HDFC")
        shows("To: Visa")
        tap("Date: Today")
        shows("OK")
        tap("Cancel")
        tap("Date: Today")
        tap("OK")
        tap("More")
        tap("Posting day")
        tap("Visa posts it on another day")
        shows("OK")
        tap("Cancel")
        tap("Done")
        tap("Save")
        said("Saved")
        val e = read { newest() }
        assertEquals(listOf("HDFC"), e.fromLines.map { it.name })
        assertEquals(listOf("Visa"), e.toLines.map { it.name })
    }

    @Test
    fun `a posting day of its own is shown on the entry and can be taken off`() {
        household {
            spend("Taj", "900", from = "Visa", date = LocalDate.parse(day()).minusDays(3).toString())
        }
        start()
        tap("Transactions")
        // In the month's first days it is on last month's list.
        val spent = LocalDate.parse(read { day() }).minusDays(3)
        val month = spent.toString().take(7)
        tap(spent.format(DateTimeFormatter.ofPattern("MMMM yyyy", Locale.UK)), part = true)
        tap("Taj", part = true)
        tap("Edit")
        tap("More")
        tap("Posting day")
        tap("Visa posts it on another day")
        // The day after the entry's own.
        val day = spent.plusDays(1)
        tap(day.format(DateTimeFormatter.ofPattern("EEEE, MMMM d, yyyy")), part = true)
        tap("OK")
        shows("Visa posts it on: ", part = true)
        tap("Done")
        shows("Posts ", part = true)
        tap("Save")
        said("Saved")
        assertEquals(day.toString(), read { newest(month) }.fromLines.single().postedOn)
        tap("Edit")
        tap("More")
        tap("Posting day")
        tap("Same day as the entry")
        tap("Done")
        tap("Save")
        said("Saved")
        assertNull(read { newest(month) }.fromLines.single().postedOn)
    }

    @Test
    fun `money lent outside the budget, and taken back into it`() {
        household()
        add("Transfer")
        type("Amount", "5000")
        tap("From: Account")
        tap("HDFC")
        tap("To: Account")
        tap("Asha")
        gone("Envelope: Optional", part = true)
        tap("Inside budget")
        shows("Envelope: Optional", part = true)
        tap("Inside budget")
        gone("Envelope: Optional", part = true)
        tap("Inside budget")
        tap("Save")
        said("Saved")
        assertEquals("5000", read { contact(contactId("Asha")) }.receivableOutside.substringBefore("."))
    }

    @Test
    fun `an account, a category and an envelope are made on the way`() {
        household()
        add("Expense")
        type("Amount", "75")
        tap("Account: Choose")
        type("Search or add new", "Meal card")
        tap("+ New account “Meal card”")
        tap("Cash")
        type("Name", "Meal card")
        type("Balance today", "300")
        tap("Add account")
        shows("Account: Meal card", part = true)
        tap("Category: Optional")
        type("Search or add new", "Snacks")
        tap("+ New category “Snacks”")
        tap("croissant")
        tap("Add category")
        shows("Category: Snacks", part = true)
        tap("Envelope: Optional")
        type("Search or add new", "Snacks")
        tap("+ New envelope “Snacks”")
        tap("Add envelope")
        shows("Envelope: Snacks", part = true)
        tap("Save")
        said("Saved")
        assertEquals("Meal card", read { newest() }.fromLines.single().name)
    }

    @Test
    fun `a gift to a contact is named after an at sign, and a payee paid before is offered`() {
        household { spend("Taj Hotel", "10") }
        add("Expense")
        type("Amount", "20")
        tap("Add a payee")
        type("Payee", "taj")
        tap("Taj Hotel")
        tap("Payee: Taj Hotel")
        type("Payee", "@as")
        tap("@Asha")
        shows("In Asha's activity, nothing owed")
        tap("Take Asha off")
        gone("In Asha's activity, nothing owed")
        tap("Payee: Asha")
        type("Payee", "@ra")
        tap("@Ravi")
        tap("Account: Choose")
        tap("HDFC")
        tap("Save")
        said("Saved")
        val ravi = read { contact(contactId("Ravi")) }
        assertEquals(1, ravi.activity.size)
        assertEquals(0, ravi.open.size)
    }

    @Test
    fun `a bill shared equally, then by amounts, covers only one's own share`() {
        household()
        add("Expense")
        type("Amount", "900")
        tap("Account: Choose")
        tap("HDFC")
        tap("Split: just me")
        shows("You")
        tap("Asha")
        shows("Asha owes you")
        shows("Your share")
        tap("Ravi")
        shows("Asha and Ravi owe you")
        tap("Amounts")
        shows("Give your own share")
        type("Your share", "500")
        type("Asha's share", "300")
        shows("Give everyone a share")
        tap("Ravi")
        type("Asha's share", "400")
        shows("Asha owes you")
        tap("Done")
        shows("Split with Asha, ₹400")
        shows("Your share ₹500")
        tap("Category: Optional")
        tap("Dining")
        tap("Envelope: Optional")
        tap("Food")
        tap("Save")
        said("Saved")
        val e = read { newest() }
        assertEquals("500", e.sharedWith!!.yourShare.substringBefore("."))
        assertEquals("500", e.categories!!.total.substringBefore("."))
        assertEquals("500", e.envelopes!!.parts.single().amount.substringBefore("."))
        // And changed again from its page.
        tap("Transactions")
        tap("Shared bill", part = true)
        tap("Edit")
        shows("Split with Asha, ₹400")
        tap("Split with Asha, ₹400")
        tap("%")
        type("Your share", "50")
        type("Asha's share", "50")
        shows("Your share")
        tap("Done")
        shows("Split with Asha, ₹450")
        tap("Save")
        said("Saved")
        assertEquals("450", read { newest() }.sharedWith!!.yourShare.substringBefore("."))
    }

    @Test
    fun `amounts typed before a bill was shared are scaled to one's own part`() {
        household()
        add("Expense")
        type("Amount", "900")
        tap("Account: Choose")
        tap("HDFC")
        tap("Category: Optional")
        hold("Dining")
        tap("Fuel")
        tap("Done")
        type("Amount for Dining", "600")
        type("Amount for Fuel", "300")
        tap("Split: just me")
        tap("Asha")
        tap("Amounts")
        tap("Done")
        tap("Save")
        shows("Give", part = true) // nobody's share is known yet
        tap("Split with Asha", part = true)
        tap("Equally")
        tap("Done")
        shows("Scaled to your ₹450 share")
        tap("Save")
        said("Saved")
        assertEquals(mapOf("Dining" to "300", "Fuel" to "150"), read { newest() }.categories!!.parts.associate { it.name to it.amount.substringBefore(".") })
    }

    @Test
    fun `a contact goes alone on their side`() {
        household()
        add("Transfer")
        type("Amount", "100")
        tap("From: Account")
        tap("Select")
        tap("HDFC")
        tap("Asha")
        tap("Done")
        shows("A contact goes alone on their side.")
    }

    @Test
    fun `an entry changed elsewhere meanwhile says why it can't be deleted`() {
        household { spend("Taj", "900") }
        start()
        tap("Transactions")
        tap("Taj", part = true)
        read { deleteEntry(newest().row.id) }
        tap("More")
        tap("Delete")
        tap("Delete")
        shows("not found", part = true)
    }

    /** Android closes the app while the person is elsewhere, and opens it again where they were. */
    @Test
    fun `what was typed is still there when Android closed the app meanwhile`() {
        household()
        val phone = StateRestorationTester(compose)
        phone.setContent {
            FinodeTheme { AddScreen(api, Books(LocalDate.now().toString(), "INR", Grouping.INDIAN), Modifier, onBack = {}, open = {}) {} }
        }
        type("Amount", "75")
        tap("Account: Choose")
        tap("HDFC")
        phone.emulateSavedInstanceStateRestore()
        shows("Account: HDFC")
        shows("75", part = true)
    }

    @Test
    fun `an income part of which is a contact's, and part of which they received`() {
        household()
        add("Income")
        type("Amount", "3000")
        tap("Split: just me")
        shows("Split with contacts")
        shows("Share an income you received with the contacts you choose.")
        tap("Shared with: Choose")
        tap("Asha")
        tap("Ravi")
        tap("Ravi")
        tap("Done")
        shows("Choose where it was earned from")
        type("Amount", "1000")
        tap("Someone else received some of it for you")
        shows("Asha received")
        tap("Done")
        tap("Account: Choose")
        tap("HDFC")
        tap("Category: Optional")
        tap("Salary")
        shows("Yours ₹2,000")
        tap("Split with Asha", part = true)
        shows("Asha (you hold it for them)")
        // Ravi has no part of it, and half of it was paid to them.
        tap("Shared with: Asha")
        tap("Ravi")
        tap("Done")
        shows("Ravi received")
        shows("Say each contact's part")
        type("Amount", "1500")
        shows("Ravi owes you")
        tap("Done")
        tap("Save")
        said("Saved")
        assertEquals("1000", read { contact(contactId("Asha")) }.payable.substringBefore("."))
        assertEquals("1500", read { contact(contactId("Ravi")) }.receivable.substringBefore("."))
    }

    @Test
    fun `the first contact is made while sharing`() {
        books { newAccount(NewAccount("HDFC", "assets.cash", balance = "500")) }
        add("Expense")
        type("Amount", "100")
        tap("Split: just me")
        shows("No contacts yet")
        tap("Add contact")
        type("Name", "Meera")
        tap("Add contact")
        shows("Meera owes you")
        tap("Done")
        shows("Split with Meera, ₹50")
    }

    @Test
    fun `the first contact is made while sharing an income`() {
        books { newAccount(NewAccount("HDFC", "assets.cash", balance = "500")) }
        add("Income")
        tap("Split: just me")
        shows("No contacts yet")
        tap("Add contact")
        type("Name", "Meera")
        tap("Add contact")
        shows("Split with contacts")
        shows("Shared with: Meera")
        tap("Shared with contacts")
        gone("Shared with: Meera")
    }

    @Test
    fun `an entry is repeated, related, changed and deleted from its page`() {
        household { spend("Taj", "900", envelope = "Food", tags = listOf("treat")) }
        start()
        tap("Transactions")
        tap("Taj", part = true)
        tap("More")
        tap("Related")
        shows("Related to Taj", part = true)
        type("Amount", "50")
        tap("Account: Choose")
        tap("HDFC")
        tap("Related to Taj", part = true)
        tap("Not related")
        tap("Save")
        said("Saved")
        tap("More")
        tap("Repeat")
        shows("Account: HDFC")
        tap("Tags: treat")
        tap("treat")
        tap("Done with tags")
        tap("Save")
        said("Saved")
        assertEquals(emptyList<String>(), read { newest() }.tags)
        tap("Edit")
        type("Amount", "950")
        tap("Save")
        said("Saved")
        tap("More")
        tap("Delete")
        shows("Delete this entry?")
        tap("Cancel")
        tap("More")
        tap("Delete")
        tap("Delete")
        said("Deleted")
    }
}
