package app.finode.data.books

import app.finode.data.api.CategoryUpdate
import app.finode.data.api.EntryForm
import app.finode.data.api.EntryRow as FormLine
import app.finode.data.api.EnvelopePartBody
import app.finode.data.api.NewAccount
import app.finode.data.api.NewCategory
import app.finode.data.api.OpeningBalance
import app.finode.data.api.Share
import app.finode.data.api.ShareContact
import java.math.BigDecimal
import java.time.Instant
import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

/** Changes and pages few people ever come to, on the rows of the household's books. */
class SeldomChangesTest {
    private val rows = workedRows("household")
    private val now = Instant.parse("2026-09-10T00:00:00Z")
    private val day = "2026-09-10"

    private fun Rows.after(vararg actions: Action) = actions.fold(this) { books, action -> books.with(action, now, day) }

    private fun account(name: String) = rows.accounts.first { it.name == name && it.contactId == null && it.systemKey == null }.id
    private val hdfc = account("HDFC")
    private val food = account("Food")
    private val bob = rows.contacts.first { it.name == "Bob" }.id

    /** The books on a phone of their own, with [actions] made on them. */
    private fun pages(vararg actions: Action, start: LocalDate = LocalDate.parse(day)): Pages {
        val copy = Copy(MemoryShelf(), { start }, { now.toEpochMilli() }, Server(workedExample("new-contact")))
        assertTrue(copy.begin("INR"))
        assertTrue(copy.make(actions.toList(), null))
        return copy.pages()!!
    }

    private fun done(purpose: String) = rows.dealings.first { it.purpose == purpose }.entryId

    @Test
    fun `an evened out entry is not deleted by itself`() {
        val said = assertThrows(Refused::class.java) { rows.after(DeleteEntry(done("netoff"), 0)) }
        assertEquals("an evened-out entry goes by itself when one of the two is undone!", said.message)
    }

    @Test
    fun `what was forgiven is owed again once that is deleted`() {
        val entry = done("forgiven")
        val after = rows.after(DeleteEntry(entry, 0))
        assertTrue(after.entries.none { it.id == entry })
        assertTrue(after.settlements.none { it.entryId == entry })
    }

    @Test
    fun `an income shared with a contact is deleted with what it left owed`() {
        val shared = EntryForm("income", day, "Rent", total = "100", share = Share("income", contacts = listOf(ShareContact(bob, theirs = "40")), accountId = hdfc))
        val with = rows.after(Record("shared", shared))
        assertTrue(with.dealings.any { it.entryId == "shared" && it.purpose == "income" })
        val without = with.after(DeleteEntry("shared", 0))
        assertTrue(without.entries.none { it.id == "shared" })
        assertEquals(rows.obligations.size, without.obligations.size)
    }

    private val gift = EntryForm("expense", day, "Cake", rows = listOf(FormLine(hdfc, "credit", "50"), FormLine(food, "debit", "50")), payeeContact = bob)

    @Test
    fun `a gift is deleted like any entry`() {
        val after = rows.after(Record("gift", gift), DeleteEntry("gift", 0))
        assertTrue(after.entries.none { it.id == "gift" })
        assertEquals(rows.dealings, after.dealings)
    }

    @Test
    fun `a gift does not become a loan`() {
        val lent = EntryForm("transfer", day, rows = listOf(FormLine(hdfc, "credit", "50"), FormLine(bob, "debit", "50")))
        val said = assertThrows(Refused::class.java) { rows.after(Record("gift", gift), ChangeEntry("gift", 0, lent)) }
        assertEquals("only a loan or a borrowing can be changed here: change the rest on the contact's page!", said.message)
    }

    @Test
    fun `the first balance with a contact makes the account it is set against`() {
        val books = newBooks("INR").after(AddContact("asha", NewContact("Asha")), OpenBalance("o", "asha", "opening", OpeningBalance("receivable", "30", day)))
        assertEquals(OPENING_BALANCES, books.accounts.first { it.id == "opening" }.name)
        assertEquals("30.00", books.lines.first { it.accountId == "opening" }.amount)
    }

    @Test
    fun `sharing a bill leaves its envelopes the person's own part`() {
        val envelope = rows.envelopes.first { it.systemKey == null && it.closedOn == null }.id
        val whole = EntryForm("expense", day, "Taj", rows = listOf(FormLine(hdfc, "credit", "900"), FormLine(food, "debit", "900")), envelopes = listOf(EnvelopePartBody(envelope, "900")))
        val shared = EntryForm(
            "expense", day, "Taj", rows = listOf(FormLine(hdfc, "credit", "900")), total = "900",
            share = Share("expense", method = "equal", contacts = listOf(ShareContact(bob))),
        )
        val after = rows.after(Record("bill", whole), ChangeEntry("bill", 0, shared))
        val move = after.moves.first { it.entryId == "bill" }.id
        val taken = after.legs.first { it.moveId == move && it.envelopeId == envelope }
        assertEquals(0, BigDecimal("-450").compareTo(BigDecimal(taken.amount)))
    }

    @Test
    fun `a category closed already stays as it is when it is deleted again`() {
        val once = rows.after(RemoveCategory(food, day))
        assertEquals(day, once.accounts.first { it.id == food }.closedOn)
        assertEquals(once, once.after(RemoveCategory(food, "2026-09-11")))
    }

    @Test
    fun `what can't be made any more shows nothing, and the rest is there`() {
        val gone = Waiting("1", ChangeCategory("gone", CategoryUpdate("Meals")), now.toString(), day)
        val fine = Waiting("2", ChangeCategory(food, CategoryUpdate("Meals")), now.toString(), day)
        assertEquals(rows.after(fine.action), rows.with(listOf(gone, fine)))
    }

    @Test
    fun `an entry started from an income category is an income`() {
        val form = pages(AddCategory("salary", NewCategory("Salary", "income", "gift"))).forms.entry(null, mapOf("category" to "salary"))!!
        assertEquals("income", form.kind)
        assertEquals("salary", form.fromRows.single().choice)
    }

    @Test
    fun `two bills due on one day are in the order of their names`() {
        fun card(name: String) = AddAccount(name, day, newId(), newId(), NewAccount(name, "liabilities.cards", statementDay = 5, dueDay = 12))
        fun spent(on: String) = Record(newId(), EntryForm("expense", "2026-09-01", "Taj", rows = listOf(FormLine(on, "credit", "9"), FormLine(null, "debit", "9"))))
        val bills = pages(card("Visa"), card("Amex"), spent("Visa"), spent("Amex")).entries.todo().cardBills
        assertEquals(listOf("Amex", "Visa"), bills.map { it.name })
    }

    @Test
    fun `books that can't be read now are not started over`() {
        val shelf = object : Shelf by MemoryShelf() {
            override fun read(): Stored = error("the file does not open")
        }
        assertFalse(Copy(shelf, { LocalDate.parse(day) }, { 0 }, Server(workedExample("new-contact"))).begin("INR"))
    }

    @Test
    fun `a shelf that only passes books on keeps nothing`() {
        val shelf = Passing()
        shelf.write(Change(Mark("one", 1, day, day), startOver = true, rows = emptyList(), deleted = emptyList()), emptyList())
        assertEquals("one", shelf.stored!!.mark.epoch)
        assertNull(shelf.read())
        shelf.owner = "asha"
        assertEquals("asha", shelf.owner)
        assertEquals(emptyList<Waiting>(), shelf.waiting())
        shelf.clear()
        assertNull(shelf.stored)
    }
}
