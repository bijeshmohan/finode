package app.finode.ui.envelopes

import app.finode.data.api.EnvelopeMoveBody
import app.finode.data.api.NewAccount
import app.finode.data.api.NewEnvelope
import app.finode.ui.app.Journey
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Test

/** Envelopes from the first one on: filled, short, covered, moved, merged, closed. */
class EnvelopesJourneyTest : Journey() {
    private fun holds(name: String) = read { envelopes().let { it.short + it.rows }.first { it.name == name } }.balance.substringBefore(".")

    @Test
    fun `the first account, then the first envelope`() {
        start()
        tap("Add account")
        tap("Add account")
        shows("Choose a type")
        tap("Cash")
        tap("Add account")
        shows("Give it a name")
        type("Name", "HDFC")
        type("Balance today", "1000")
        tap("Add account")
        said("Account added")
        shows("Make your first envelope")
        tap("Groceries")
        type("Name", " ")
        tap("Add envelope")
        shows("Give it a name")
        type("Name", "Groceries")
        type("Note", "Every week")
        tap("Add envelope")
        said("Envelope added")
        shows("Put money in an envelope", part = true)
        tap("Groceries")
        shows("This envelope is empty")
        tap("Fill envelope")
        type("Amount", "200")
        tap("Move money")
        said("Moved")
        assertEquals("200", holds("Groceries"))
        tap("More")
        tap("Edit envelope")
        type("Name", "Food")
        tap("Save changes")
        said("Envelope saved")
        tap("More")
        tap("Delete envelope")
        tap("Cancel")
        tap("More")
        tap("Delete envelope")
        tap("Delete")
        shows("Envelopes")
    }

    @Test
    fun `several are filled at once, and again as last time`() {
        household { moveEnvelopeMoney(EnvelopeMoveBody(fromEnvelopeId = envelopeId("Food"), amount = "1000")); fillEnvelopes(mapOf(envelopeId("Food") to "1000")) }
        start()
        tap("Fill envelopes")
        tap("Fill envelopes")
        shows("Enter an amount for at least one envelope")
        tap("Same as last fill for all")
        type("Fill Car", "500")
        tap("Fill envelopes")
        said("Filled")
        assertEquals("2000", holds("Food"))
        tap("Fill envelopes")
        tap("Same as last fill · ₹500")
        tap("Fill envelopes")
        said("Filled")
        assertEquals("1000", holds("Car"))
    }

    @Test
    fun `a short one is covered, and more than there is asks first`() {
        household { spend("Taj", "1300", envelope = "Food") }
        start()
        tap("Cover Food")
        tap("Move money")
        said("Moved")
        assertEquals("0", holds("Food"))
        tap("Food")
        shows("₹1,300", part = true)
        tap("Move")
        tap("To: Car")
        tap("Food")
        type("Amount", "")
        tap("Move money")
        shows("Choose two different places")
        tap("To: Food")
        tap("Car")
        tap("Move money")
        shows("Enter an amount")
        type("Amount", "50")
        tap("Move money")
        shows("it will be short. Move it anyway?", part = true)
        tap("Move anyway")
        said("Moved")
        assertEquals("-50", holds("Food"))
        shows("moved out", part = true)
        tap("Taj", part = true)
        shows("Dining", part = true)
    }

    @Test
    fun `what is over is taken back from the fullest, and an entry is sorted`() {
        household {
            moveEnvelopeMoney(EnvelopeMoveBody(toEnvelopeId = envelopeId("Car"), amount = "5000"))
            spend("Rent", "49000")
        }
        start()
        shows("1 entry to sort")
        tap("Take back")
        shows("From: Car")
        tap("Move money")
        said("Moved")
        tap("Sort")
        shows("Envelope · ₹49,000")
        tap("Rent", part = true)
        tap("Choose an envelope", part = true)
        tap("Add an envelope")
        tap("Envelope 1: Choose")
        tap("Car")
        type("Amount", "50000")
        shows("₹1,000 more than the entry")
        tap("Save")
        shows("The rows add up to more than ₹49,000")
        type("Amount", "9000")
        shows("₹40,000 in no envelope")
        tap("Add an envelope")
        tap("Save")
        shows("Choose an envelope for each row")
        tap("Envelope 2: Choose")
        tap("Car")
        tap("Save")
        shows("Each one only once")
        tap("Envelope 2: Car")
        tap("Food")
        shows("All ₹49,000 is in envelopes")
        tap("Save")
        gone("Save")
        tap("Back")
        shows("Everything is sorted")
    }

    @Test
    fun `what credit is owed is kept, and one envelope is merged into another`() {
        household { spend("Taj", "400", from = "Visa", envelope = "Food") }
        start()
        tap("Credit Dues")
        shows("Kept for what you owe on credit", part = true)
        tap("Move")
        type("Amount", "100")
        tap("Move money")
        shows("Tap Move anyway to take it all the same.")
        tap("Move anyway")
        said("Moved")
        shows("Holds ₹300 of ₹400 owed", part = true)
        tap("Cover")
        tap("Move money")
        said("Moved")
        tap("Back")
        tap("Food")
        tap("More")
        tap("Merge into…")
        tap("Into: Choose")
        tap("Car")
        shows("Car after merging")
        tap("Merge into Car")
        said("Food merged into Car")
        assertEquals(1, read { envelopes() }.rows.size)
    }

    @Test
    fun `another month is looked at by its bar`() {
        household { spend("Old", "10", envelope = "Food", date = LocalDate.parse(day()).minusMonths(2).toString()) }
        start()
        tap("Food")
        tap(LocalDate.parse(read { day() }).minusMonths(2).format(DateTimeFormatter.ofPattern("MMMM yyyy", Locale.UK)), part = true)
        shows("Old", part = true)
        gone("Fill")
        tap("Envelopes")
        tap("Coming up")
        shows("To-do")
    }

    @Test
    fun `a quiet month leads to the nearest with something, and what is only to come leaves an envelope empty`() {
        household {
            newEnvelope(NewEnvelope("Trip"))
            spend("Tickets", "10", envelope = "Trip", date = LocalDate.parse(day()).plusMonths(1).toString())
        }
        start()
        tap("Food")
        tap(LocalDate.parse(read { day() }).minusMonths(1).format(DateTimeFormatter.ofPattern("MMMM yyyy", Locale.UK)), part = true)
        shows("Nothing in", part = true)
        tap("Go to", part = true)
        shows("Filled from Unallocated")
        back()
        tap("Trip")
        shows("This envelope is empty")
    }

    @Test
    fun `nothing at all is not moved, and the sheet says why`() {
        household()
        start()
        tap("Food")
        tap("Fill")
        type("Amount", "0")
        tap("Move money")
        shows("must be", part = true)
        assertEquals("1000", holds("Food"))
    }

    @Test
    fun `with no envelopes yet, an entry's first is made from its page`() {
        books {
            newAccount(NewAccount("HDFC", "assets.cash", balance = "1000"))
            spend("Shop", "100", on = null)
        }
        start()
        tap("Transactions")
        tap("Shop", part = true)
        tap("Choose an envelope", part = true)
        shows("Make one for what this was spent on, and the ₹100 comes out of it.")
        tap("New envelope")
        type("Name", "Home")
        tap("Add envelope")
        shows("All ₹100 is in envelopes")
        tap("Remove")
        shows("₹100 in no envelope")
        tap("Add an envelope")
        tap("Envelope 1: Choose")
        tap("Home")
        tap("Save")
        gone("Save")
        assertEquals("-100", holds("Home"))
    }
}
