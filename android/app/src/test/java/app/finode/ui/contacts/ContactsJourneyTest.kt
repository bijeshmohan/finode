package app.finode.ui.contacts

import app.finode.data.api.NewAccount
import app.finode.data.api.NewCategory
import app.finode.data.api.OpeningBalance
import app.finode.ui.app.Journey
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** Who owes whom, from meeting a contact to being even with them. */
class ContactsJourneyTest : Journey() {
    private fun contacts() {
        start()
        tap("Menu")
        tap("Contacts")
    }

    private fun with(name: String) {
        contacts()
        tap(name, part = true)
        shows("Back")
    }

    private fun whole(amount: String) = amount.substringBefore(".")

    @Test
    fun `a contact is met with what they owe, changed, archived and restored`() {
        books {
            newAccount(NewAccount("HDFC", "assets.cash", balance = "500"))
            newCategory(NewCategory("Gifts", "income", "gift"))
        }
        contacts()
        shows("No contacts yet")
        tap("Add contact")
        tap("Add contact")
        shows("Give them a name")
        type("Name", "Meera")
        type("Phone", "98450")
        type("Email", "meera@example.com")
        type("Notes", "From college")
        tap("You owe them")
        type("Amount", "300")
        tap("Since: ", part = true)
        tap("OK")
        tap("Since: ", part = true)
        tap("Cancel")
        tap("Add contact")
        said("Contact added")
        tap("Meera", part = true)
        shows("You owe Meera")
        shows("98450 · meera@example.com")
        shows("From college")
        tap("More")
        tap("Edit")
        type("Phone", "")
        type("Name", "Meera R")
        tap("Save changes")
        said("Saved")
        shows("Meera R")
        tap("More")
        tap("Meera R let you off")
        shows("What they let you off is earning", part = true)
        tap("Let off")
        shows("Choose a category")
        tap("Earned as: Choose")
        shows("Income categories")
        tap("Gifts")
        tap("Let off")
        said("Let off")
        shows("All settled up")
        tap("More")
        tap("Archive")
        said("Contact archived. Their history stays.")
        tap("Show archived")
        tap("Meera R", part = true)
        shows("archived · ", part = true)
        tap("More")
        tap("Restore Meera R")
        said("Contact restored")
    }

    @Test
    fun `someone never dealt with is removed, someone dealt with is archived`() {
        household { addOpening(contactId("Asha"), OpeningBalance("receivable", "100", day())) }
        with("Ravi")
        shows("Nothing with Ravi yet")
        tap("More")
        tap("Remove")
        tap("Cancel")
        tap("More")
        tap("Remove")
        tap("Remove")
        said("Contact removed")
        tap("Asha", part = true)
        tap("More")
        tap("Remove")
        tap("Remove")
        shows("Asha", part = true)
        assertTrue(read { contacts("all").rows.none { it.name == "Ravi" } })
    }

    @Test
    fun `what is owed is lent, settled in part and forgiven`() {
        household()
        with("Asha")
        tap("Lend")
        tap("Inside budget") // from a contact's page it starts outside
        type("Amount", "1000")
        tap("From: Account")
        tap("HDFC")
        tap("Save")
        said("Saved")
        shows("Asha owes you")
        tap("Settle")
        shows("Asha pays you back", part = true)
        type("Amount", "")
        tap("Settle up")
        shows("Enter an amount")
        type("Amount", "400")
        tap("Settle up")
        shows("Choose where it came in")
        tap("Paid into: Choose")
        tap("HDFC")
        tap("Settle up")
        said("Settled")
        shows("400 of 1,000 paid", part = true)
        assertEquals("600", whole(read { contact(contactId("Asha")) }.receivable))
        tap("More")
        tap("Forgive Asha")
        shows("What you let go is spending in the category you choose.", part = true)
        type("Amount", "")
        tap("Forgive")
        shows("Enter an amount")
        type("Amount", "600")
        type("Note", "Birthday")
        tap("Date: ", part = true)
        tap("OK")
        tap("Spent as: Choose")
        tap("Dining")
        tap("Forgive")
        said("Forgiven")
        shows("All settled up")
    }

    @Test
    fun `an opening balance is added, looked at, changed and reversed`() {
        household()
        with("Asha")
        tap("More")
        tap("Add an opening balance")
        shows("it counts in Unallocated.", part = true)
        tap("Outside the budget")
        shows("a large loan", part = true)
        tap("Save")
        shows("Enter an amount")
        type("Amount", "2000")
        tap("Since: ", part = true)
        tap("OK")
        type("Note", "Bike")
        tap("Save")
        said("Opening balance saved")
        shows("Owes you ₹2,000 outside the budget")
        tap("outside the budget", part = true)
        shows("Open entry")
        tap("Edit")
        shows("Outside the budget.")
        tap("You owe Asha")
        type("Amount", "1500")
        type("Note", "Scooter")
        tap("Save")
        said("Opening balance saved")
        shows("You owe ₹1,500 outside the budget")
        assertEquals("1500", whole(read { contact(contactId("Asha")) }.payableOutside))
        tap("outside the budget", part = true)
        tap("Open entry")
        shows("Scooter")
        tap("Back")
        tap("outside the budget", part = true)
        tap("Reverse")
        tap("Cancel")
        tap("Reverse")
        tap("Reverse")
        said("Reversed")
    }

    @Test
    fun `what is owed outside the budget is settled and forgiven there`() {
        household {
            addOpening(contactId("Asha"), OpeningBalance("receivable", "2000", day(), outside = true))
            addOpening(contactId("Asha"), OpeningBalance("payable", "50", day()))
            addOpening(contactId("Ravi"), OpeningBalance("payable", "700", day(), outside = true))
        }
        with("Asha")
        shows("You owe ₹50 inside the budget", part = true)
        tap("Settle outside")
        shows("Kind: Transfer")
        type("Amount", "500")
        tap("To: Account")
        tap("HDFC")
        tap("Save")
        said("Saved")
        assertEquals("1500", whole(read { contact(contactId("Asha")) }.receivableOutside))
        tap("More")
        tap("Forgive Asha (outside the budget)")
        shows("Letting it go stays outside it.", part = true)
        tap("Forgive")
        said("Forgiven")
        tap("Settle")
        shows("You pay Asha back", part = true)
        tap("Settle up")
        shows("Choose where it went from")
        tap("Paid from: Choose")
        tap("HDFC")
        tap("Settle up")
        said("Settled")
        tap("Back")
        tap("Ravi", part = true)
        tap("More")
        tap("Ravi let you off (outside the budget)")
        shows("Being let off stays outside it.", part = true)
        tap("Let off")
        said("Let off")
        shows("All settled up")
    }

    @Test
    fun `what was paid back meanwhile leaves nothing to forgive`() {
        household { addOpening(contactId("Asha"), OpeningBalance("receivable", "300", day())) }
        start()
        tap("Menu")
        tap("Contacts")
        tap("Asha", part = true)
        shows("Asha owes you")
        read { settle(contactId("Asha"), theyPay = true, "300", accountId("HDFC")) }
        tap("More")
        tap("Forgive Asha")
        shows("Nothing is owed either way with Asha.")
    }

    @Test
    fun `the list is narrowed to who owes and who is owed`() {
        household { addOpening(contactId("Asha"), OpeningBalance("receivable", "200", day())) }
        contacts()
        shows("Settled up", part = true)
        tap("You owe")
        shows("You owe no one.")
        tap("Owe you")
        gone("Ravi", part = true)
        shows("Asha", part = true)
    }
}
