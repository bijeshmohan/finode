package app.finode.ui.entry

import android.view.ViewGroup
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.junit4.StateRestorationTester
import androidx.core.graphics.Insets
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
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

    /** The number pad comes up or goes away, as the phone tells the page. */
    private fun pad(height: Int) {
        val view = screenOfPhone().findViewById<ViewGroup>(android.R.id.content).getChildAt(0)
        compose.runOnUiThread {
            val insets = WindowInsetsCompat.Builder().setInsets(WindowInsetsCompat.Type.ime(), Insets.of(0, 0, 0, height)).build()
            ViewCompat.dispatchApplyWindowInsets(view, insets)
        }
        compose.waitForIdle()
    }

    @Test
    fun `an expense is three taps`() {
        household()
        start()
        tap("New transaction")
        chosen("Expense")
        type("Amount", "250")
        gone("Fund") // outside the budget and never used
        tap("HDFC")
        gone("All accounts")
        shows("From: HDFC")
        tap("Save")
        said("Saved")
        val e = read { newest() }
        assertEquals("250.00", e.row.amount)
        assertEquals(listOf("HDFC"), e.fromLines.map { it.name })
    }

    @Test
    fun `a transfer is asked for one side and then the other`() {
        household()
        add("Transfer")
        type("Amount", "500")
        tap("HDFC")
        shows("From: HDFC")
        gone("HDFC") // what it came from is not offered again
        tap("Visa")
        shows("To: Visa")
        tap("Save")
        said("Saved")
        assertEquals(listOf("Visa"), read { newest() }.toLines.map { it.name })
    }

    @Test
    fun `an account goes along between an expense and an income, and All lists every one`() {
        household()
        add("Expense")
        type("Amount", "70")
        tap("All accounts")
        tap("Fund")
        shows("From: Fund")
        tap("Income")
        shows("Into: Fund")
        tap("Expense")
        shows("From: Fund")
    }

    @Test
    fun `the usual accounts stand over the number pad and leave with it`() {
        household()
        add("Expense")
        type("Amount", "70")
        pad(800)
        shows("All accounts")
        pad(0)
        gone("All accounts")
        shows("Tags")
        // Typing something else says nothing of accounts either.
        type("Amount", "80")
        shows("All accounts")
        tap("Add a payee")
        gone("All accounts")
        pad(800)
        pad(0)
        shows("Payee")
    }

    @Test
    fun `an expense with everything on it`() {
        household()
        add("Expense")
        type("Amount", "1250.50")
        tap("Add a payee")
        type("Payee", "Taj")
        enter("Payee")
        shows("Taj")
        tap("From: Account")
        tap("HDFC")
        tap("Category: Optional")
        tap("Dining")
        tap("Envelope: Optional")
        shows("₹1,000 left")
        tap("Food")
        shows("₹250.50 short", part = true)
        tap("Tags")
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
        tap("Note")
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
        tap("From: Account")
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
        tap("From: Account")
        type("Search or add new", "Meal card")
        tap("+ New account “Meal card”")
        tap("Cash")
        type("Name", "Meal card")
        type("Balance today", "300")
        tap("Add account")
        shows("From: Meal card", part = true)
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
        tap("Taj Hotel")
        type("Payee", "@as")
        tap("@Asha")
        shows("In Asha's activity, nothing owed")
        tap("Take Asha off")
        gone("In Asha's activity, nothing owed")
        tap("Change the payee")
        type("Payee", "@ra")
        tap("@Ravi")
        tap("From: Account")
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
        tap("From: Account")
        tap("HDFC")
        tap("With: just me")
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
        shows("With Asha, ₹400")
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
        shows("With Asha, ₹400")
        tap("With Asha, ₹400")
        tap("%")
        type("Your share", "50")
        type("Asha's share", "50")
        shows("Your share")
        tap("Done")
        shows("With Asha, ₹450")
        tap("Save")
        said("Saved")
        assertEquals("450", read { newest() }.sharedWith!!.yourShare.substringBefore("."))
    }

    @Test
    fun `amounts typed before a bill was shared are scaled to one's own part`() {
        household()
        add("Expense")
        type("Amount", "900")
        tap("From: Account")
        tap("HDFC")
        tap("Category: Optional")
        hold("Dining")
        tap("Fuel")
        tap("Done")
        type("Amount for Dining", "600")
        type("Amount for Fuel", "300")
        tap("With: just me")
        tap("Asha")
        tap("Amounts")
        tap("Done")
        tap("Save")
        shows("Give", part = true) // nobody's share is known yet
        tap("With Asha", part = true)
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
        tap("From: Account")
        tap("HDFC")
        phone.emulateSavedInstanceStateRestore()
        shows("From: HDFC")
        shows("75", part = true)
    }

    @Test
    fun `an income part of which is a contact's, and part of which they received`() {
        household()
        add("Income")
        type("Amount", "3000")
        tap("With: just me")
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
        tap("Into: Account")
        tap("HDFC")
        tap("Category: Optional")
        tap("Salary")
        shows("Yours ₹2,000")
        tap("With Asha", part = true)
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
        tap("With: just me")
        shows("No contacts yet")
        tap("Add contact")
        type("Name", "Meera")
        tap("Add contact")
        shows("Meera owes you")
        tap("Done")
        shows("With Meera, ₹50")
    }

    @Test
    fun `the first contact is made while sharing an income`() {
        books { newAccount(NewAccount("HDFC", "assets.cash", balance = "500")) }
        add("Income")
        tap("With: just me")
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
        tap("From: Account")
        tap("HDFC")
        tap("Related to Taj", part = true)
        tap("Not related")
        tap("Save")
        said("Saved")
        tap("More")
        tap("Repeat")
        shows("From: HDFC")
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
