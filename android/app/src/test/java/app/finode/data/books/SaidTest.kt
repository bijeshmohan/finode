package app.finode.data.books

import app.finode.data.api.AccountUpdate
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.CategoryPartBody
import app.finode.data.api.CategoryUpdate
import app.finode.data.api.ContactWrite
import app.finode.data.api.EntryForm
import app.finode.data.api.EntryRow as FormRow
import app.finode.data.api.EnvelopePartBody
import app.finode.data.api.Forgive
import app.finode.data.api.NewAccount
import app.finode.data.api.NewCategory
import app.finode.data.api.NewEnvelope
import app.finode.data.api.OpeningBalance
import app.finode.data.api.ProfileUpdate
import app.finode.data.api.Share
import app.finode.data.api.ShareContact
import app.finode.data.api.SignInStore
import app.finode.data.api.TokenPair
import java.io.File
import java.time.LocalDate
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test

/** What the books say of a change that could not be saved, of who recorded an entry, and of what they refuse. */
class SaidTest {
    private val rows = Server(Json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "household.json").readText()).jsonObject).rows()
    private val today = LocalDate.parse("2026-09-10")
    private fun pages(rows: Rows = this.rows) = Pages(Ledger(rows), today)

    @Test
    fun `every kind of change has its words`() {
        val account = rows.accounts.first { it.name == "HDFC" }.id
        val category = rows.accounts.first { it.name == "Groceries" }.id
        val envelope = rows.envelopes.first { it.systemKey == null }
        val contact = rows.contacts.first()
        val form = EntryForm("expense", "2026-09-10", "Taj", rows = listOf(FormRow(account, "credit", "5"), FormRow(category, "debit", "3"), FormRow(null, "debit", "x")))
        val said = mapOf(
            Record("t", form) to Said("New entry", "Taj", "3.00", "expense", "2026-09-10"),
            ChangeEntry("t", 0, form.copy(payee = "", total = "9")) to Said("Changed", null, "9", "expense", "2026-09-10"),
            DeleteEntry("t", 0) to Said("Deleted"),
            SortCategories("t", 0, listOf(CategoryPartBody(category, "5"), CategoryPartBody("gone", "1"))) to Said("Categories: Groceries, ?"),
            SortEnvelopes("t", 0, listOf(EnvelopePartBody(envelope.id, "5"))) to Said("Envelopes: ${envelope.name}"),
            SortEnvelopes("t", 0, emptyList()) to Said("Envelopes: none"),
            MoveMoney("m", MoveForm("2026-09-10", null, envelope.id, "5")) to Said("Unallocated to ${envelope.name}", amount = "5", date = "2026-09-10"),
            MoveMoney("m", MoveForm("2026-09-10", "gone", null, "5")) to Said("? to Unallocated", amount = "5", date = "2026-09-10"),
            AddAccount("a", "2026-09-10", "t", "o", NewAccount("Axis", "assets.cash", balance = "5")) to Said("New account", "Axis", "5", date = "2026-09-10"),
            AddAccount("a", "2026-09-10", "t", "o", NewAccount("Axis", "assets.cash")) to Said("New account", "Axis", date = "2026-09-10"),
            ChangeAccount(account, "2026-09-10", "t", "o", AccountUpdate(balance = "7")) to Said("Changed account", "HDFC", "7", date = "2026-09-10"),
            CloseAccount(account, "2026-09-10") to Said("Closed account", "HDFC"),
            ReopenAccount(account) to Said("Reopened account", "HDFC"),
            DeleteAccount(account) to Said("Deleted account", "HDFC"),
            AddCategory("c", NewCategory("Fun", "expense", "gift")) to Said("New category", "Fun"),
            ChangeCategory(category, CategoryUpdate(icon = "gift")) to Said("Changed category", "Groceries"),
            RemoveCategory(category, "2026-09-10") to Said("Deleted category", "Groceries"),
            ReopenCategory(category) to Said("Reopened category", "Groceries"),
            AddEnvelope("e", NewEnvelope("Gifts")) to Said("New envelope", "Gifts"),
            ChangeEnvelope(envelope.id, CategoryUpdate(details = "x")) to Said("Changed envelope", envelope.name),
            RemoveEnvelope(envelope.id, "2026-09-10", "m") to Said("Deleted envelope", envelope.name),
            MergeEnvelope(envelope.id, "gone") to Said("Merged envelopes", "${envelope.name} into ?"),
            RenameTag("fod", "food") to Said("Renamed tag", "fod to food"),
            DeleteTag("food") to Said("Deleted tag", "food"),
            ChangeSettings(ProfileUpdate(currency = "KWD")) to Said("Changed settings"),
            AddContact("p", NewContact("Asha")) to Said("New contact", "Asha"),
            ChangeContact(contact.id, ContactChange(phone = "1")) to Said("Changed contact", contact.name),
            ArchiveContact(contact.id) to Said("Archived contact", contact.name),
            RestoreContact(contact.id) to Said("Restored contact", contact.name),
            RemoveContact(contact.id) to Said("Removed contact", contact.name),
            OpenBalance("t", contact.id, "o", OpeningBalance("receivable", "5", "2026-09-10")) to Said("Owed before finode", contact.name, "5", date = "2026-09-10"),
            ChangeOpening("t", 0, OpeningChange(amount = "6")) to Said("Changed what was owed before finode", amount = "6"),
            Settle("t", contact.id, Settlement("received", "5", "2026-09-10", account)) to Said("Settled up", contact.name, "5", date = "2026-09-10"),
            LetGo("t", contact.id, Forgive("received", "5", date = "2026-09-10")) to Said("Forgiven", contact.name, "5", date = "2026-09-10"),
        )
        for ((action, words) in said) assertEquals(action.toString(), words, pages().forms.said(action))
    }

    @Test
    fun `an entry an assistant had a hand in says who made it and who changed it`() {
        val entry = rows.entries.first()
        fun by(made: String?, changed: String?) = pages(rows.copy(entries = rows.entries.map { if (it.id == entry.id) it.copy(createdVia = made, updatedVia = changed) else it }))
            .entries.entry(entry.id)!!.let { it.addedBy to it.changedBy }
        assertEquals(null to null, by("web", "web"))
        for ((origin, name) in mapOf("web" to "the app", "api" to "the API", "import" to "an import", "recurring" to "a recurring transaction")) {
            assertEquals(name to "Claude", by(origin, "mcp:Claude"))
        }
        assertEquals("Claude" to null, by("mcp:Claude", "mcp:Claude"))
    }

    private val api = Api(
        "http://127.0.0.1:9",
        object : SignInStore {
            override fun load(): TokenPair? = null
            override fun save(tokens: TokenPair) = Unit
            override fun clear() = Unit
        },
        shelf = MemoryShelf(),
    )

    private fun refused(says: String, work: suspend () -> Unit) {
        val error = assertThrows(ApiError::class.java) { runBlocking { work() } }
        assertEquals(says, error.message)
    }

    @Test
    fun `what can't be is refused in words`() {
        runBlocking {
            api.open { "INR" }
            api.newAccount(NewAccount("HDFC", "assets.cash", balance = "500"))
            api.newAccount(NewAccount("Wallet", "assets.cash"))
            for (name in listOf("Food", "Fun")) api.newCategory(NewCategory(name, "expense", "gift"))
            api.newCategory(NewCategory("Salary", "income", "gift"))
            api.addContact(ContactWrite("Asha"))
            api.addOpening(api.contacts().rows.first().id, OpeningBalance("receivable", "100", api.day()))
        }
        fun account(name: String) = runBlocking { api.accounts() }.kinds.flatMap { it.cards }.first { it.name == name }.id
        fun category(name: String, kind: String = "expense") = runBlocking { api.categoryChoices(kind) }.first { it.label == name }.id
        val asha = runBlocking { api.contacts() }.rows.first().id
        val day = runBlocking { api.day() }
        fun form(kind: String, vararg rows: FormRow) = EntryForm(kind, day, "Taj", rows = rows.toList())
        fun newest() = runBlocking { api.transactions() }.rows.first { it.title == "Taj" }.id

        val food = category("Food")
        runBlocking { api.saveEntry(form("expense", FormRow(account("HDFC"), "credit", "50"), FormRow(food, "debit", "50"))) }
        refused("'Salary' is an income category: this entry needs an expense one!") { api.setEntryCategories(newest(), listOf(CategoryPartBody(category("Salary", "income"), "50"))) }
        val fun_ = category("Fun")
        runBlocking {
            api.saveEntry(form("expense", FormRow(account("HDFC"), "credit", "5"), FormRow(fun_, "debit", "5")).copy(payee = "Fair"))
            api.deleteCategory(fun_)
        }
        refused("'Fun' is closed: restore it first, or choose another!") { api.setEntryCategories(newest(), listOf(CategoryPartBody(fun_, "50"))) }
        refused("a contact can be named on an expense or an income only: use a transfer to lend or borrow!") {
            api.saveEntry(form("transfer", FormRow(account("HDFC"), "credit", "5"), FormRow(account("Wallet"), "debit", "5")).copy(payeeContact = asha))
        }
        runBlocking { api.forgive(asha, Forgive("receivable", "40", food, day)) }
        val forgiven = runBlocking { api.transactions() }.rows.first { it.title != "Taj" && it.amount.contains("40") }.id
        refused("This is part of what you did with a contact: change it from their page.") { api.setEntryCategories(forgiven, emptyList()) }
        assertEquals("You let go of what Asha owed you: it counts as spending in its category.", runBlocking { api.contactEntry(asha, forgiven) }.notes.first { "let go" in it })
    }

    @Test
    fun `a shared income that doesn't add up is refused in words`() {
        runBlocking {
            api.open { "INR" }
            api.newAccount(NewAccount("HDFC", "assets.cash", balance = "500"))
            api.addContact(ContactWrite("Asha"))
        }
        val hdfc = runBlocking { api.accounts() }.kinds.flatMap { it.cards }.first { it.name == "HDFC" }.id
        val asha = runBlocking { api.contacts() }.rows.first().id
        fun form(kind: String, total: String, share: Share) = EntryForm(kind, runBlocking { api.day() }, "Taj", total = total, share = share)
        fun income(total: String, vararg contacts: ShareContact) = form("income", total, Share("income", contacts = contacts.toList(), accountId = hdfc))
        refused("amounts can have at most 2 decimal places!") { api.saveEntry(income("100", ShareContact(asha, theirs = "5.001"))) }
        refused("the money received adds up to 150, not the total 100: say where the rest went!") { api.saveEntry(income("100", ShareContact(asha, received = "150"))) }
        refused("the accounts add up to 60, not the bill's 100: say what each one paid!") {
            api.saveEntry(form("expense", "100", Share("expense", method = "equal", contacts = listOf(ShareContact(asha)))).copy(rows = listOf(FormRow(hdfc, "credit", "60"))))
        }
    }

    @Test
    fun `an entry that mixes money in and out is sorted elsewhere`() {
        runBlocking {
            api.open { "INR" }
            api.newAccount(NewAccount("HDFC", "assets.cash", balance = "500"))
            api.newCategory(NewCategory("Food", "expense", "gift"))
        }
        val entry = rows.entries.first { e -> rows.lines.count { it.entryId == e.id } == 2 }
        val income = rows.accounts.first { it.name == "Income" && it.parentId == null }.id
        val expense = rows.accounts.first { it.name == "Expenses" && it.parentId == null }.id
        val lines = rows.lines.filter { it.entryId == entry.id }
        val mixed = rows.copy(
            lines = rows.lines - lines.toSet() + listOf(lines.first { it.debit }.copy(accountId = expense), lines.first { !it.debit }.copy(accountId = income)),
            dealings = rows.dealings.filter { it.entryId != entry.id },
        )
        val said = assertThrows(Refused::class.java) { mixed.with(SortCategories(entry.id, 0, emptyList()), java.time.Instant.parse("2026-09-10T00:00:00Z"), today.toString()) }
        assertEquals("This entry mixes money in and out: change its categories on Edit.", said.message)
    }

    @Test
    fun `a day or a month that is none is taken for none`() {
        assertNull(monthOrNull("2026-13"))
        assertNull(dayOrNull("2026-02-30"))
        assertEquals("2026-09", pickedMonth("soon", today).toString())
    }
}
