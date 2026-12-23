package app.finode.books

import app.finode.api.ListFilter
import kotlinx.serialization.KSerializer
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.serializer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.net.URLDecoder
import java.time.LocalDate

/** backend/tests/worked: books, and what the server answers for every page on them. The phone's own pages, worked out
 * from the same rows, must say exactly the same. */
class WorkedPagesTest {
    private val json = Json { ignoreUnknownKeys = true }

    private fun <T> rows(example: JsonObject, table: String, of: KSerializer<T>): List<T> =
        example.getValue("rows").jsonObject[table]?.let { json.decodeFromJsonElement(ListSerializer(of), it) }.orEmpty()

    private fun ledger(example: JsonObject) = Ledger(
        Rows(
            profile = rows(example, "profiles", ProfileRow.serializer()).single(),
            accounts = rows(example, "accounts", AccountRow.serializer()),
            entries = rows(example, "transactions", EntryRow.serializer()),
            lines = rows(example, "postings", LineRow.serializer()),
            tags = rows(example, "tags", TagRow.serializer()),
            entryTags = rows(example, "transaction_tags", EntryTagRow.serializer()),
        ),
    )

    private inline fun <reified T> check(where: String, answer: JsonElement, mine: T): Boolean {
        assertEquals(where, json.decodeFromJsonElement(serializer<T>(), answer), mine)
        return true
    }

    /** Compares one page; false for one the phone does not work out itself yet. */
    private fun page(ledger: Ledger, today: LocalDate, path: String, answer: JsonElement): Boolean {
        val where = path.substringBefore('?').removePrefix("/api/")
        val asked = path.substringAfter('?', "").split('&').filter { it.isNotEmpty() }
            .associate { it.substringBefore('=') to URLDecoder.decode(it.substringAfter('='), "UTF-8") }
        val accounts = AccountPages(ledger, today)
        val lists = ListPages(ledger, today)
        val offset = asked["offset"]?.toInt() ?: 0
        return when {
            where == "views/accounts" -> check(path, answer, accounts.accounts())
            where.startsWith("views/accounts/") ->
                check(path, answer, accounts.account(where.substringAfterLast('/'), offset, asked["cycle"], asked["month"])!!)
            where == "views/transaction-filters" -> check(path, answer, lists.filters())
            where == "views/transactions" -> {
                val filter = ListFilter(asked["account"], asked["category"], asked["merchant"], asked["tag"])
                val limit = asked["limit"]?.toInt() ?: ListPages.PAGE
                check(path, answer, lists.transactions(asked["month"], filter, asked["q"].orEmpty(), asked["kind"], offset, limit))
            }
            else -> false
        }
    }

    private fun example(name: String) {
        val example = json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "$name.json").readText()).jsonObject
        val ledger = ledger(example)
        var compared = 0
        for (day in example.getValue("days").jsonArray.map { it.jsonObject }) {
            val today = LocalDate.parse(day.getValue("today").jsonPrimitive.content)
            for (page in day.getValue("pages").jsonArray.map { it.jsonObject }) {
                if (page(ledger, today, page.getValue("path").jsonPrimitive.content, page.getValue("answer"))) compared++
            }
        }
        assertTrue("$name compared only $compared pages", compared >= 10)
    }

    @Test
    fun newPerson() = example("new-person")

    @Test
    fun cards() = example("cards")

    @Test
    fun household() = example("household")

    @Test
    fun many() = example("many")
}
