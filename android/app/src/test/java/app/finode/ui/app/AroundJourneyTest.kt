package app.finode.ui.app

import android.net.ConnectivityManager
import androidx.compose.ui.Modifier
import app.finode.data.api.NewAccount
import app.finode.data.api.NewEnvelope
import app.finode.data.api.OpeningBalance
import app.finode.data.books.Server
import app.finode.money.Grouping
import app.finode.ui.categories.CategoryScreen
import app.finode.ui.components.Books
import app.finode.ui.components.FinodeTheme
import app.finode.ui.entry.AddScreen
import app.finode.ui.envelopes.EnvelopeScreen
import java.io.File
import java.time.LocalDate
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.shadows.ShadowNetwork

/** What stands around the pages: the first steps, the bell, the network coming and going, and what could not be saved. */
class AroundJourneyTest : Journey() {
    @Test
    fun `before the first account the types stand there, each opening its form`() {
        books()
        start()
        tap("Accounts")
        shows("Add the places your money is. Pick one to start; you can add the rest later.")
        tap("Credit")
        shows("Statement day", part = true)
        tap("Close sheet")
        tap("Cash")
        type("Name", "HDFC")
        tap("Add account")
        shows("Net worth")
        tap("How net worth is worked out")
        shows("Every account at what was paid, Reserve, Loan and contacts included.")
        tap("Close sheet")
    }

    @Test
    fun `closed accounts wait behind a button`() {
        household {
            for ((name, type) in listOf("Old" to "assets.cash", "Car loan" to "liabilities.loan")) {
                newAccount(NewAccount(name, type))
                accountAction(accountId(name), "close")
            }
        }
        start()
        tap("Accounts")
        shows("Visa")
        gone("Old", part = true)
        tap("Load more")
        shows("Old", part = true)
        shows("Car loan", part = true)
        tap("Hide closed accounts")
        gone("Old", part = true)
        gone("Car loan", part = true)
    }

    @Test
    fun `a kind with no categories says what one is for`() {
        books()
        start()
        tap("Categories")
        for (kind in listOf("Income", "Expense")) {
            tap(kind)
            shows("No ${kind.lowercase()} categories")
        }
        tap("Add category")
        shows("New category", part = true)
    }

    @Test
    fun `a closed category is restored from its page`() {
        household {
            spend("Taj", "900")
            deleteCategory(categoryId("Dining"))
        }
        val id = read { transactionFilters() }.categories.first { it.name == "Dining" }.id
        val said = mutableListOf<String>()
        compose.setContent {
            FinodeTheme { CategoryScreen(api, Books(LocalDate.now().toString(), "INR", Grouping.INDIAN), id, 0, Modifier, {}, {}, { said += it }) }
        }
        shows("Closed on", part = true)
        tap("Restore category")
        compose.waitUntil(5_000) { said == listOf("Category restored") }
        assertTrue(read { categoryChoices("expense") }.any { it.label == "Dining" })
    }

    @Test
    fun `the bell has the bills to pay, and with none says what is next`() {
        val today = LocalDate.now()
        fun day(of: LocalDate) = of.dayOfMonth.coerceAtMost(28)
        household {
            newAccount(NewAccount("Amex", "liabilities.cards", statementDay = day(today.minusDays(5)), dueDay = day(today.plusDays(1))))
            spend("Taj", "900", from = "Amex", date = today.minusDays(10).toString())
        }
        start()
        tap("Coming up")
        tap("Pay the Amex bill", part = true)
        shows("Pay bill")
        back()
        shows("Needs you")
    }

    @Test
    fun `an unused tag list leads to recording`() {
        books()
        start()
        tap("Menu")
        tap("Tags")
        shows("No tags yet")
        tap("Record a transaction")
        shows("Amount")
    }

    @Test
    fun `a tag is renamed and deleted from its sheet`() {
        household { spend("Taj", "900", tags = listOf("fod")) }
        start()
        tap("Menu")
        tap("Tags")
        tap("fod", part = true)
        type("", "food")
        tap("Rename")
        said("Tag renamed")
        tap("food", part = true)
        tap("Delete tag")
        tap("Delete")
        said("Tag deleted")
        shows("No tags yet")
    }

    @Test
    fun `an envelope with nothing in it is deleted, one with entries closed`() {
        household {
            spend("Taj", "900", envelope = "Food")
            newEnvelope(NewEnvelope("Trip"))
        }
        start()
        for ((name, said) in listOf("Car" to "Envelope deleted", "Food" to "Envelope closed: it has entries")) {
            tap(name)
            tap("More")
            tap("Delete", part = true)
            shows("Delete $name?")
            tap("Delete")
            said(said)
        }
    }

    @Test
    fun `what is kept for credit says so once nothing is owed`() {
        household { spend("Taj", "900", from = "Visa") }
        val dues = read { envelopes() }.credit!!.envelopeId
        read { deleteEntry(newest().row.id) }
        compose.setContent {
            FinodeTheme { EnvelopeScreen(api, Books(LocalDate.now().toString(), "INR", Grouping.INDIAN), dues, 0, Modifier, {}, {}, {}) }
        }
        shows("Nothing owed on credit")
    }

    /** An entry's Edit, opened on what its form can't show. */
    private fun edits(id: String, says: String): List<String> {
        val opened = mutableListOf<String>()
        compose.setContent {
            FinodeTheme { AddScreen(api, Books(LocalDate.now().toString(), "INR", Grouping.INDIAN), Modifier, editId = id, onBack = {}, open = { opened += it }) {} }
        }
        shows(says, part = true)
        return opened
    }

    @Test
    fun `an entry done with a contact is changed from their page`() {
        household { addOpening(contactId("Asha"), OpeningBalance("receivable", "300", day())) }
        read { settle(contactId("Asha"), theyPay = true, "100", accountId("HDFC")) }
        val opened = edits(read { transactions() }.rows.first { "100" in it.amount }.id, "This entry is done with a contact.")
        tap("Open their page")
        assertEquals(listOf("contact/" + read { contactId("Asha") }), opened)
    }

    @Test
    fun `an entry with more sides than the form has is changed on the web`() {
        household()
        val opening = read { transactions() }.rows.first { it.title == "Opening balance" }.id
        assertEquals(emptyList<String>(), edits(opening, "This entry has more lines than this screen shows."))
    }

    private fun synced() {
        site.books = Server(Json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "household.json").readText()).jsonObject)
        site.gone = false
        read { signIn("asha@example.com", "secret") }
    }

    @Test
    fun `what the server could not make is decided on by the person`() {
        synced()
        site.answers["POST /api/sync"] = 200 to """{"status": "refused", "reason": "The limit of envelopes is reached."}"""
        read {
            newEnvelope(NewEnvelope("Gifts"))
            newEnvelope(NewEnvelope("Books"))
            sendWaiting()
        }
        start()
        tap("2 changes couldn't be saved. Tap to fix them.")
        shows("This couldn't be saved")
        shows("The limit of envelopes is reached.", part = true)
        shows("New envelope", part = true)
        tap("Discard")
        gone("This couldn't be saved")
        tap("1 change couldn't be saved. Tap to fix it.")
        site.answers.remove("POST /api/sync")
        tap("Try again")
        gone("couldn't be saved", part = true)
        read { sendWaiting() }
        assertTrue(site.books.all("envelopes").toString().contains("Books"))
        assertEquals(false, site.books.all("envelopes").toString().contains("Gifts"))
    }

    @Test
    fun `coming back to a server that refuses to sync leaves the pages as they were`() {
        synced()
        site.answers["POST /api/sync"] = 409 to """{"detail": "Not now."}"""
        read { newEnvelope(NewEnvelope("Gifts")) }
        start()
        compose.waitUntil(5_000) { site.asked.any { it.first == "POST /api/sync" } && site.http.dispatcher.runningCallsCount() == 0 }
        // The refusal reaches the page a moment after the call ended, and nothing is seen of it.
        repeat(10) {
            Thread.sleep(20)
            compose.waitForIdle()
        }
        shows("Gifts", part = true)
    }

    @Test
    fun `back in reach the books are read again`() {
        synced()
        start()
        shows("Unallocated", part = true)
        val network = ShadowNetwork.newInstance(7)
        val callbacks = shadowOf(RuntimeEnvironment.getApplication().getSystemService(ConnectivityManager::class.java)).networkCallbacks
        compose.runOnUiThread { callbacks.forEach { it.onLost(network) } }
        compose.waitForIdle()
        compose.runOnUiThread { callbacks.forEach { it.onAvailable(network) } }
        shows("Unallocated", part = true)
    }
}
