package app.finode.ui.app

import app.finode.data.api.Api
import app.finode.data.api.Site
import app.finode.data.api.TokenPair
import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/** A phone that is signed in and has no copy of the books: its pages are the server's answers, and what goes wrong with one
 * is said on the page, with a way to try again. */
class NoBooksJourneyTest : Journey() {
    override val api: Api by lazy { Api(site.address, signIn.apply { pair = Json.decodeFromString(TokenPair.serializer(), Site.pair()) }, http = site.http) }

    private val pages = Json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "household.json").readText()).jsonObject
        .getValue("days").jsonArray.first().jsonObject.getValue("pages").jsonArray
        .associate { it.jsonObject.getValue("path").jsonPrimitive.content to it.jsonObject.getValue("answer").toString() }

    @Before
    fun server() {
        site.gone = false
        site.books.today = "2026-09-10"
        pages.forEach { (path, answer) -> site.answers["GET $path"] = 200 to answer }
        site.answers["GET /api/profile/"] = 200 to """{"default_currency": "INR"}"""
    }

    @Test
    fun `a server that can't be reached is said, and tried again`() {
        site.gone = true
        start()
        shows("offline", part = true)
        site.gone = false
        tap("Try again")
        shows("Unallocated", part = true)
        site.answers["GET /api/views/accounts"] = 500 to "{}"
        tap("Accounts")
        shows("finode is having trouble. Please try again.")
        site.answers["GET /api/views/accounts"] = 200 to pages.getValue("/api/views/accounts")
        tap("Try again")
        shows("Net worth")
    }

    @Test
    fun `an account that is not there says so, and what can't be saved is said on the form`() {
        start()
        tap("Accounts")
        shows("HDFC")
        val hdfc = pages.entries.first { "?" !in it.key && it.key.startsWith("/api/views/accounts/") && "\"name\":\"HDFC\"" in it.value.replace(": ", ":") }.key
        site.answers["GET $hdfc"] = 404 to """{"detail": "Not found."}"""
        tap("HDFC", part = true)
        shows("account", part = true)
        back()
        tap("New transaction")
        tap("Expense")
        type("Amount", "12")
        site.answers["POST /api/entries"] = 400 to """{"detail": "The day's limit is reached."}"""
        tap("From", part = true)
        tap("HDFC", part = true)
        tap("Save")
        shows("The day's limit is reached.")
        assertTrue(site.asked.any { it.first == "POST /api/entries" })
    }
}
