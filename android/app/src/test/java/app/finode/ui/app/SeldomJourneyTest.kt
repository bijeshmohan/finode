package app.finode.ui.app

import app.finode.data.api.AccountUpdate
import app.finode.data.api.Api
import app.finode.data.api.EntryForm
import app.finode.data.api.EntryRow
import app.finode.data.api.NewAccount
import app.finode.data.books.MemoryShelf
import app.finode.ui.components.FinodeTheme
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Test

/** The phone keeps its files closed until it is unlocked. */
class LockedJourneyTest : Journey() {
    private val shelf = MemoryShelf()
    override val api: Api by lazy { Api(site.address, signIn, shelf = shelf, http = site.http) }

    @Test
    fun `books that don't open yet are said, and tried again`() {
        books()
        val app = Api(site.address, signIn, shelf = shelf.apply { shut = true }, http = site.http)
        compose.setContent { FinodeTheme { App(app) } }
        shows("Your books on this phone don’t open right now. Unlock the phone, then try again.")
        shelf.shut = false
        tap("Try again")
        shows("Add your first account")
    }
}

/** Ways through the app that few take. */
class SeldomJourneyTest : Journey() {
    /** From the cycle a card is in to the bill before it. */
    private fun latestStatement(card: String) {
        val end = read { account(accountId(card)) }.cycle!!.cycles.filter { !it.current }.maxOf { it.end }
        tap(LocalDate.parse(end).format(DateTimeFormatter.ofPattern("MMMM", Locale.UK)), part = true)
    }

    @Test
    fun `an income's category is chosen from the income categories`() {
        household {
            saveEntry(EntryForm("income", day(), "Acme", rows = listOf(EntryRow(accountId("HDFC"), "debit", "900"), EntryRow(null, "credit", "900"))))
        }
        start()
        tap("Transactions")
        tap("Acme", part = true)
        tap("Choose", part = true)
        tap("Add a category")
        tap("Category 1", part = true)
        shows("Income categories")
        tap("Salary")
        tap("Save")
        shows("Salary")
        assertEquals("Salary", read { newest() }.categories!!.parts.single().name)
    }

    @Test
    fun `a closed category and envelope keep their names in the split`() {
        household {
            spend("Taj", "900", envelope = "Food")
            deleteCategory(categoryId("Dining"))
            deleteEnvelope(envelopeId("Food"))
        }
        start()
        tap("Transactions")
        tap("Taj", part = true)
        tap("Food", part = true)
        shows("Envelope 1: Food")
        shows("All ₹900 is in envelopes")
        type("Amount", "800")
        tap("Save")
        gone("Save")
        assertEquals(listOf("Food" to "800.00"), read { newest() }.envelopes?.parts?.map { it.name to it.amount })
        tap("Dining", part = true)
        shows("Category 1: Dining")
        type("Amount", "600")
        tap("Save")
        gone("Save")
        assertEquals(listOf("Dining" to "600.00"), read { newest() }.categories?.parts?.map { it.name to it.amount })
    }

    @Test
    fun `related entries are on the slip and lead to each other`() {
        household {
            spend("Taj", "900")
            val first = newest().row.id
            saveEntry(
                EntryForm(
                    "income", day(), "Refund", relatedId = first,
                    rows = listOf(EntryRow(accountId("HDFC"), "debit", "100"), EntryRow(null, "credit", "100")),
                ),
            )
        }
        start()
        tap("Transactions")
        tap("Refund", part = true)
        tap("Taj", part = true)
        shows("Refund", part = true)
    }

    @Test
    fun `a bill paid before its day has nothing left to pay`() {
        household {
            updateAccount(accountId("Visa"), AccountUpdate(billRounding = "nearest"))
            spend("Taj", "900.40", from = "Visa", date = LocalDate.parse(day()).minusDays(28).toString())
        }
        read {
            newAccount(NewAccount("Amex", "liabilities.cards", statementDay = 5, dueDay = 20))
            spend("Shop", "70", from = "Amex", date = LocalDate.parse(day()).minusDays(28).toString())
        }
        val bill = read { account(accountId("Visa")) }.bill!!
        read {
            saveEntry(EntryForm("transfer", day(), null, rows = listOf(EntryRow(accountId("HDFC"), "credit", bill.bill), EntryRow(accountId("Visa"), "debit", bill.bill))))
        }
        start()
        tap("Accounts")
        tap("Visa", part = true)
        latestStatement("Visa")
        shows("paid since", part = true)
        shows("nothing left to pay", part = true)
        back()
        tap("Amex", part = true)
        latestStatement("Amex")
        shows("left to pay,", part = true)
    }

    @Test
    fun `the next bill is said while none is due`() {
        household {
            val far = LocalDate.parse(day()).plusDays(20)
            val visa = accountId("Visa")
            updateAccount(visa, AccountUpdate(statementDay = LocalDate.parse(day()).minusDays(2).dayOfMonth.coerceAtMost(28), dueDay = far.dayOfMonth.coerceAtMost(28)))
            spend("Taj", "900", from = "Visa", date = LocalDate.parse(day()).minusDays(28).toString())
        }
        start()
        tap("Coming up")
        shows("Next is the Visa bill", part = true)
    }

    @Test
    fun `a contact with a long past shows the newest and counts the rest`() {
        household {
            val asha = contactId("Asha")
            repeat(32) { n ->
                saveEntry(
                    EntryForm("expense", day(), "Gift $n", payeeContact = asha, rows = listOf(EntryRow(accountId("HDFC"), "credit", "5"), EntryRow(categoryId("Dining"), "debit", "5"))),
                )
            }
        }
        start()
        tap("Menu")
        tap("Contacts")
        tap("Asha", part = true)
        shows("2 older entries not shown.")
    }
}
