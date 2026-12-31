package app.finode.data.api

import app.finode.data.books.ContactChange
import app.finode.data.books.ListPages
import app.finode.data.books.OpeningChange
import java.io.File
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

/** A phone that has no books of its own yet: the server answers its pages, with the worked examples' own answers, and does
 * what the person asks for. */
class ServerPagesTest {
    @get:Rule
    val folder = TemporaryFolder()

    @get:Rule
    internal val site = Site()

    private class Kept(var pair: TokenPair?) : SignInStore {
        override fun load() = pair
        override fun save(tokens: TokenPair) { pair = tokens }
        override fun clear() { pair = null }
    }

    private val json = Json { ignoreUnknownKeys = true }
    private val kept = Kept(json.decodeFromString(TokenPair.serializer(), Site.pair()))
    private val cache by lazy { ViewCache(folder.root) }
    private val api by lazy { Api(site.address, kept, cache, http = site.http) }
    private val pages: Map<String, String> by lazy {
        val example = Json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "household.json").readText()).jsonObject
        example.getValue("days").jsonArray.first().jsonObject.getValue("pages").jsonArray.associate { it.jsonObject.getValue("path").jsonPrimitive.content to it.jsonObject.getValue("answer").toString() }
    }

    @Before
    fun answers() = pages.forEach { (path, answer) -> site.answers["GET $path"] = 200 to answer }

    private fun id(list: String) = pages.keys.first { it.startsWith(list) && it.length >= list.length + 36 }.removePrefix(list).take(36)

    /** What the server was asked by [work], and what came with it. */
    private fun asks(what: String, body: String = "", work: suspend () -> Unit) {
        runBlocking { work() }
        assertEquals(what, site.asked.last().first)
        assertTrue("$body in ${site.asked.last().second}", site.asked.last().second.contains(body))
    }

    @Test
    fun `every page is the server's`() {
        val account = id("/api/views/accounts/")
        val envelope = id("/api/views/envelope/")
        val known = pages.keys.first { Regex("/api/envelopes/[^/]{36}").matches(it) }.takeLast(36)
        val category = id("/api/views/categories/")
        val contact = id("/api/views/contacts/")
        val entry = id("/api/views/transactions/")
        asks("GET /api/views/home") { api.home() }
        asks("GET /api/views/envelopes") { api.envelopes() }
        asks("GET /api/views/envelope/$envelope") { assertTrue(api.envelope(envelope).months.isNotEmpty()) }
        asks("GET /api/views/envelope/$envelope?month=2026-08") { api.envelope(envelope, "2026-08") }
        asks("GET /api/envelopes/$known") { api.envelopeInfo(known) }
        asks("GET /api/views/to-sort") { api.toSort() }
        asks("GET /api/categories/?kind=expense") { assertTrue("the root and closed ones left out", api.categoryChoices("expense").none { it.label == "Uncategorised" }) }
        asks("GET /api/views/accounts") { assertTrue(api.accounts().toString().contains("HDFC")) }
        asks("GET /api/views/accounts/$account") { api.account(account) }
        asks("GET /api/views/categories?tab=income") { api.categories("income") }
        asks("GET /api/views/categories/$category?month=2026-08") { api.category(category, "2026-08") }
        asks("GET /api/views/contacts?show=owed") { api.contacts("owed") }
        asks("GET /api/views/contacts/$contact") { api.contact(contact) }
        val (_, with, _, done) = pages.keys.first { "/entries/" in it && "/contacts/" in it }.removePrefix("/api/views/").split("/")
        asks("GET /api/views/contacts/$with/entries/$done") { api.contactEntry(with, done) }
        site.answers["GET /api/views/opening-form"] = 200 to pages.entries.first { it.key.startsWith("/api/views/opening-form") }.value
        asks("GET /api/views/opening-form?contact_id=$contact") { api.openingForm(contact) }
        site.answers["GET /api/views/contacts/$contact/forgive"] = 200 to pages.entries.first { it.key.contains("/forgive") }.value
        asks("GET /api/views/contacts/$contact/forgive") { api.forgiveForm(contact) }
        asks("GET /api/views/contacts/$contact/forgive?outside=true") { api.forgiveForm(contact, outside = true) }
        asks("GET /api/views/todo") { api.todo() }
        asks("GET /api/views/coming-up") { api.comingUp() }
        asks("GET /api/views/transactions/$entry") { assertNull("nothing on the phone to compare it with", api.entrySeen(entry).first) }
        asks("GET /api/views/transaction-filters") { api.transactionFilters() }
        asks("GET /api/views/entry-form") { api.entryForm() }
        asks("GET /api/views/account-form?account_id=$account") { api.accountForm(account) }
        asks("GET /api/views/category-form?root=income") { api.categoryForm(null, "income") }
        asks("GET /api/tags/") { api.tags() }
        asks("GET /api/tags/suggestions?payee=DMart") { api.tagSuggestions("DMart") }
        asks("GET /api/transactions/payee-suggestions?payee=a") { api.payeeSuggestions("a", contactsOnly = false) }
        site.answers["GET /api/profile/"] = 200 to """{"default_currency": "INR"}"""
        asks("GET /api/profile/") { assertEquals("INR", api.profile().currency) }
    }

    @Test
    fun `a long list is read on until there is enough of it`() = runBlocking {
        val first = pages.getValue("/api/views/transactions?month=2026-09&offset=0&limit=20")
        val second = pages.getValue("/api/views/transactions?month=2026-09&offset=20&limit=20")
        val size = json.decodeFromString(TransactionsView.serializer(), first).rows.size
        site.answers["GET /api/views/transactions?month=2026-09&offset=0&limit=${ListPages.PAGE}"] = 200 to first
        site.answers["GET /api/views/transactions"] = 200 to second
        val month = api.transactions("2026-09")
        assertEquals(month.total, month.rows.size)
        assertTrue(month.rows.size > size)
        assertEquals(2, site.asked.count { it.first.startsWith("GET /api/views/transactions") })
        // A server that says there is more and gives none is not asked for ever.
        site.answers["GET /api/views/transactions"] = 200 to JsonObject(Json.parseToJsonElement(second).jsonObject + ("rows" to JsonArray(emptyList()))).toString()
        assertTrue(api.transactions("2026-09").rows.size >= size)

        val account = pages.entries.first { it.key.startsWith("/api/views/accounts/") && "?" !in it.key && "\"entries\":[{" in it.value }
        fun part(more: Boolean, next: Int) = account.value.replace(Regex("\"has_more\":\\w+"), "\"has_more\":$more").replace(Regex("\"next_offset\":\\d+"), "\"next_offset\":$next")
        site.answers["GET ${account.key}"] = 200 to part(true, 20)
        site.answers["GET ${account.key}?offset=20"] = 200 to part(false, 40)
        val once = json.decodeFromString(AccountView.serializer(), account.value).entries.size
        val page = api.account(account.key.substringAfterLast('/'), shown = 40)
        assertEquals(once * 2, page.entries.size)
        assertFalse(page.hasMore)
    }

    @Test
    fun `what the person does is done by the server`() {
        for (path in listOf("moves", "fill", "", "e/merge")) site.answers["POST /api/envelopes/$path"] = 200 to "{}"
        asks("POST /api/envelopes/moves", "\"amount\":\"5\"") { api.moveEnvelopeMoney(EnvelopeMoveBody(null, "e", "5")) }
        asks("POST /api/envelopes/fill", "\"e\":\"5\"") { api.fillEnvelopes(mapOf("e" to "5")) }
        asks("POST /api/envelopes/", "Food") { api.newEnvelope(NewEnvelope("Food")) }
        site.answers["PATCH /api/envelopes/e"] = 200 to "{}"
        asks("PATCH /api/envelopes/e", "Meals") { api.updateEnvelope("e", CategoryUpdate("Meals")) }
        site.answers["POST /api/envelopes/e/merge"] = 200 to """{"source": "A", "into": "B", "balance_moved": "1", "into_balance": "2", "balance_after": "3"}"""
        asks("POST /api/envelopes/e/merge?dry_run=true", "\"into\":\"f\"") { assertEquals("3", api.envelopeMerge("e", "f").balanceAfter) }
        asks("POST /api/envelopes/e/merge?dry_run=false") { api.mergeEnvelope("e", "f") }
        site.answers["DELETE /api/envelopes/e"] = 200 to """{"outcome": "closed"}"""
        asks("DELETE /api/envelopes/e") { assertEquals("closed", api.deleteEnvelope("e").outcome) }

        site.answers["PUT /api/transactions/t/categories"] = 200 to "{}"
        asks("PUT /api/transactions/t/categories", "\"category_id\":\"c\"") { api.setEntryCategories("t", listOf(CategoryPartBody("c", "5"))) }
        site.answers["PUT /api/envelopes/entries/t"] = 200 to "{}"
        asks("PUT /api/envelopes/entries/t", "\"envelope_id\":\"e\"") { api.setEntryEnvelopes("t", listOf(EnvelopePartBody("e", "5"))) }
        site.answers["DELETE /api/transactions/t"] = 204 to ""
        asks("DELETE /api/transactions/t") { api.deleteEntry("t") }
        val form = EntryForm("expense", "2026-09-10", "Taj", rows = listOf(EntryRow("a", "credit", "5")))
        val saved = 200 to """{"transaction_id": "t", "recorded": "Recorded"}"""
        site.answers["POST /api/entries"] = saved
        site.answers["PUT /api/entries/t"] = saved
        asks("POST /api/entries", "Taj") { api.saveEntry(form) }
        asks("PUT /api/entries/t", "Taj") { api.updateEntry("t", form) }

        for (path in listOf("", "p/archive", "p/opening-balance", "p/forgive", "p/settlements", "p/entries/t/reverse")) site.answers["POST /api/contacts/$path"] = 200 to "{}"
        asks("POST /api/contacts/", "Asha") { api.addContact(ContactWrite("Asha", opening = OpeningBalance("they_owe", "5", "2026-09-10"))) }
        site.answers["PATCH /api/contacts/p"] = 200 to "{}"
        asks("PATCH /api/contacts/p", "Ash") { api.updateContact("p", ContactChange(name = "Ash")) }
        asks("POST /api/contacts/p/archive") { api.contactAction("p", "archive") }
        site.answers["DELETE /api/contacts/p"] = 200 to """{"outcome": "archived"}"""
        asks("DELETE /api/contacts/p") { assertEquals("archived", api.removeContact("p")) }
        asks("POST /api/contacts/p/opening-balance", "they_owe") { api.addOpening("p", OpeningBalance("they_owe", "5", "2026-09-10")) }
        site.answers["PATCH /api/transfers/t"] = 200 to "{}"
        asks("PATCH /api/transfers/t", "\"amount\":\"6\"") { api.updateOpening("t", OpeningChange(amount = "6")) }
        asks("POST /api/contacts/p/forgive", "they_owe") { api.forgive("p", Forgive("they_owe", "5", date = "2026-09-10")) }
        asks("POST /api/contacts/p/settlements", "received") { api.settle("p", theyPay = true, "5", "a") }
        asks("POST /api/contacts/p/settlements", "sent") { api.settle("p", theyPay = false, "5", "a") }
        asks("POST /api/contacts/p/entries/t/reverse") { api.reverseEntry("p", "t") }

        for (path in listOf("", "a/close", "a/reopen")) site.answers["POST /api/accounts/$path"] = 200 to "{}"
        asks("POST /api/accounts/", "assets.cash") { api.newAccount(NewAccount("HDFC", "assets.cash")) }
        site.answers["PATCH /api/accounts/a"] = 200 to "{}"
        asks("PATCH /api/accounts/a", "Axis") { api.updateAccount("a", AccountUpdate("Axis")) }
        asks("POST /api/accounts/a/close") { api.accountAction("a", "close") }
        asks("POST /api/accounts/a/reopen") { api.accountAction("a", "reopen") }
        site.answers["DELETE /api/accounts/a"] = 204 to ""
        asks("DELETE /api/accounts/a") { api.deleteAccount("a") }

        for (path in listOf("", "c/reopen")) site.answers["POST /api/categories/$path"] = 200 to "{}"
        asks("POST /api/categories/", "utensils") { api.newCategory(NewCategory("Food", "expense", "utensils")) }
        site.answers["PATCH /api/categories/c"] = 200 to "{}"
        asks("PATCH /api/categories/c", "\"tint\":null") { api.updateCategory("c", CategoryUpdate("Meals", sendsTint = true)) }
        asks("PATCH /api/categories/c", "\"tint\":\"red\"") { api.updateCategory("c", CategoryUpdate(tint = "red", sendsTint = true)) }
        site.answers["POST /api/categories/c/delete"] = 200 to """{"outcome": "deleted"}"""
        asks("POST /api/categories/c/delete") { assertEquals("deleted", api.deleteCategory("c").outcome) }
        asks("POST /api/categories/c/reopen") { api.reopenCategory("c") }

        val tag = 200 to """{"tag": "food", "uses": 1, "last_used": "2026-09-10"}"""
        site.answers["PATCH /api/tags/fod"] = tag
        asks("PATCH /api/tags/fod", "Food") { assertEquals("food", api.renameTag("fod", "Food")) }
        site.answers["DELETE /api/tags/food"] = 204 to ""
        asks("DELETE /api/tags/food") { api.deleteTag("food") }
        site.answers["PATCH /api/profile/"] = 200 to """{"default_currency": "KWD"}"""
        asks("PATCH /api/profile/", "KWD") { assertEquals("KWD", api.updateProfile(ProfileUpdate(currency = "KWD")).currency) }
    }

    @Test
    fun `nothing changed asks for nothing`() = runBlocking {
        api.updateEnvelope("e", CategoryUpdate())
        api.updateContact("p", ContactChange())
        api.updateOpening("t", OpeningChange())
        api.updateAccount("a", AccountUpdate())
        assertTrue(site.asked.isEmpty())
    }

    @Test
    fun `files come from the server and go to it`() = runBlocking {
        site.answers["GET /api/export"] = 200 to "date,payee"
        val (name, bytes) = api.export("csv")
        assertEquals("export", name)
        assertArrayEquals("date,payee".encodeToByteArray(), bytes)
        site.answers["GET /api/backup"] = 409 to """{"detail": "Not now."}"""
        assertEquals("Not now.", assertThrows(ApiError::class.java) { runBlocking { api.backup() } }.message)
        site.answers["POST /api/import"] = 200 to """{"transactions": 2}"""
        assertEquals(2, api.importFile("a.csv", "date".encodeToByteArray(), dryRun = true).transactions)
        assertEquals("POST /api/import?dry_run=true", site.asked.last().first)
        site.answers["POST /api/restore"] = 200 to """{"accounts": 3}"""
        assertEquals(3, api.restoreFile("a.json", "{}".encodeToByteArray(), dryRun = false).accounts)
        site.gone = true
        assertTrue(assertThrows(ApiError::class.java) { runBlocking { api.backup() } }.offline)
        assertTrue(assertThrows(ApiError::class.java) { runBlocking { api.deleteTag("food") } }.offline)
    }

    @Test
    fun `what the server refuses is said in its words`() {
        fun said(status: Int, body: String): ApiError {
            site.answers["GET /api/views/todo"] = status to body
            return assertThrows(ApiError::class.java) { runBlocking { api.todo() } }
        }
        assertEquals("Too many.", said(429, """{"detail": "Too many."}""").message)
        assertEquals("mixed", said(400, """{"detail": {"message": "No.", "code": "mixed"}}""").code)
        assertEquals("Something went wrong.", said(400, """{"detail": {}}""").message)
        assertEquals("Enter a date.", said(422, """{"detail": [{"msg": "Enter a date."}]}""").message)
        assertEquals("Please check what you entered.", said(422, """{"detail": []}""").message)
        assertEquals("finode is having trouble. Please try again.", said(500, "<html>").message)
        assertEquals("Something went wrong.", said(400, "{}").message)
    }

    @Test
    fun `a page read before opens without a network, and old copies go`() = runBlocking {
        assertThrows("not saved yet", ApiError::class.java) { runBlocking { withContext(SavedFirst) { api.todo() } } }
        val page = api.todo()
        site.gone = true
        assertEquals(page, api.todo())
        assertEquals(page, withContext(SavedFirst) { api.todo() })
        assertTrue(assertThrows(ApiError::class.java) { runBlocking { api.toSort() } }.offline)
        cache.forgetBefore(System.currentTimeMillis() - 60_000)
        assertEquals(page, api.todo())
        cache.forgetBefore(System.currentTimeMillis() + 60_000)
        assertThrows(ApiError::class.java) { runBlocking { api.todo() } }
        Prefetch.run(api) // nothing to reach: left alone
    }

    @Test
    fun `a saved page this version can't read is no page`() = runBlocking {
        api.todo()
        assertTrue(savedCopy { api.todo() } != null)
        folder.root.listFiles()!!.forEach { it.writeText("""{"card_bills": 1}""") }
        assertNull(savedCopy { api.todo() })
        assertNull("never read", savedCopy { api.toSort() })
    }

    @Test
    fun `a sign-in is renewed when it ran out, once`() = runBlocking {
        site.refuse = "a."
        site.answers["POST /api/auth/token/refresh"] = 200 to Site.pair(access = "b")
        api.todo()
        assertTrue(kept.pair!!.accessToken.startsWith("b."))
        assertEquals(listOf("GET /api/views/todo", "POST /api/auth/token/refresh", "GET /api/views/todo"), site.asked.map { it.first })

        // A server in trouble is not a refusal: the person stays signed in.
        site.refuse = "b."
        site.answers["POST /api/auth/token/refresh"] = 503 to "{}"
        assertTrue(assertThrows(ApiError::class.java) { runBlocking { api.toSort() } }.offline)
        assertTrue(api.signedIn.value)

        // Renewed and refused all the same: signed out, not asked for ever.
        site.answers["POST /api/auth/token/refresh"] = 200 to Site.pair(access = "b")
        assertThrows(ApiError::class.java) { runBlocking { api.toSort() } }
        assertFalse(api.signedIn.value)
    }

    @Test
    fun `after the account is deleted nothing stays, and otherwise everything does`() = runBlocking {
        api.todo()
        site.answers["POST /api/auth/token/refresh"] = 200 to Site.pair(access = "b")
        api.leaveIfDeleted()
        assertTrue(kept.pair!!.accessToken.startsWith("b."))
        site.gone = true
        api.leaveIfDeleted()
        assertTrue(api.signedIn.value)
        site.gone = false
        site.answers["POST /api/auth/token/refresh"] = 401 to "{}"
        api.leaveIfDeleted()
        assertFalse(api.signedIn.value)
        assertNull(kept.pair)
        assertTrue(folder.root.listFiles()!!.isEmpty())
        api.leaveIfDeleted() // nobody is signed in: nothing to ask
        assertEquals("POST /api/auth/token/refresh", site.asked.last().first)
    }

    @Test
    fun `a crash is told without who says so`() = runBlocking {
        site.answers["POST /api/crashes"] = 204 to ""
        api.crashed(CrashReport("1.0", "Android 16", "Pixel", "IllegalStateException", listOf("App.kt:1")))
        assertTrue(site.sent("POST /api/crashes").contains("Pixel"))
        assertNull(site.signedBy.last())
    }

    @Test
    fun `a page on the web is at the same address`() {
        assertEquals("${site.address}profile/data#delete-account", api.web("/profile/data", "delete-account"))
    }
}
