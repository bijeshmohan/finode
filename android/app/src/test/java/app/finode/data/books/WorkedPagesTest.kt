package app.finode.data.books

import app.finode.data.api.ListFilter
import java.io.File
import java.net.URLDecoder
import java.time.LocalDate
import kotlinx.serialization.KSerializer
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.encodeToJsonElement
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.serializer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

/** shared/examples/worked: books, and what the server answers for every page on them. The phone's own pages, worked out
 * from the same rows, must say exactly the same. */
class WorkedPagesTest {
    private val json = Json { ignoreUnknownKeys = true; encodeDefaults = true }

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
            envelopes = rows(example, "envelopes", EnvelopeRow.serializer()),
            moves = rows(example, "moves", MoveRow.serializer()),
            legs = rows(example, "legs", LegRow.serializer()),
            contacts = rows(example, "contacts", ContactRow.serializer()),
            dealings = rows(example, "dealings", DealingRow.serializer()),
            obligations = rows(example, "obligations", ObligationRow.serializer()),
            settlements = rows(example, "settlements", SettlementRow.serializer()),
            splits = rows(example, "splits", SplitRow.serializer()),
            shares = rows(example, "shares", ShareRow.serializer()),
        ),
    )

    private inline fun <reified T> check(where: String, answer: JsonElement, mine: T): Boolean {
        val theirs = json.decodeFromJsonElement(serializer<T>(), answer)
        assertEquals(where, plain(json.encodeToJsonElement(theirs)), plain(json.encodeToJsonElement(mine)))
        return true
    }

    /** The server writes nothing as "0" in some places and "0.00" in others: the same money. */
    private fun plain(answer: JsonElement): JsonElement = when (answer) {
        is JsonObject -> JsonObject(answer.mapValues { plain(it.value) })
        is JsonArray -> JsonArray(answer.map(::plain))
        else -> if (answer == JsonPrimitive("0")) JsonPrimitive("0.00") else answer
    }

    /** The categories a split can choose from, of all the server lists. */
    private fun open(answer: JsonElement) = JsonArray(
        answer.jsonArray.filter { it.jsonObject["system_key"] == JsonNull }
            .map { JsonObject(it.jsonObject + ("label" to it.jsonObject.getValue("name"))) },
    )

    /** Compares one page; false for one the phone does not work out itself yet. */
    private fun page(ledger: Ledger, today: LocalDate, path: String, answer: JsonElement): Boolean {
        val where = path.substringBefore('?').removePrefix("/api/")
        val asked = path.substringAfter('?', "").split('&').filter { it.isNotEmpty() }
            .associate { it.substringBefore('=') to URLDecoder.decode(it.substringAfter('='), "UTF-8") }
        val pages = Pages(ledger, today)
        val accounts = pages.accounts
        val lists = pages.lists
        val last = where.substringAfterLast('/')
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
            where == "views/envelopes" -> check(path, answer, pages.sorting.envelopes())
            where.startsWith("views/envelope/") -> check(path, answer, pages.envelopes.envelope(last, asked["month"])!!)
            where.startsWith("envelopes/entries/") -> check(path, answer, pages.envelopes.split(last))
            where == "views/to-sort" -> check(path, answer, pages.sorting.toSort())
            where == "views/categories" -> check(path, answer, pages.sorting.categories(asked.getValue("tab")))
            where.startsWith("views/categories/") -> check(path, answer, pages.sorting.category(last, asked["month"])!!)
            where.startsWith("transactions/") && last == "categories" -> check(path, answer, pages.sorting.split(where.split('/')[1]))
            where == "views/contacts" -> check(path, answer, pages.contacts.contacts(asked.getValue("show")))
            where.startsWith("views/contacts/") && "/entries/" in where ->
                check(path, answer, pages.contacts.entry(where.split('/')[2], last)!!)
            where.startsWith("views/contacts/") && last != "forgive" -> check(path, answer, pages.contacts.contact(last)!!)
            last == "forgive" -> check(path, answer, pages.dealings.forgive(where.split('/')[2], asked["outside"] == "true")!!)
            where == "views/opening-form" -> check(path, answer, pages.dealings.opening(asked.getValue("contact_id"), asked["transaction_id"])!!)
            where.startsWith("views/transactions/") -> check(path, answer, pages.entries.entry(last)!!)
            where == "views/coming-up" -> check(path, answer, pages.entries.comingUp())
            where == "views/home" -> check(path, answer, pages.envelopes.glance())
            where == "views/todo" -> check(path, answer, pages.entries.todo())
            where == "tags/" -> check(path, answer, pages.entries.tags())
            where == "views/entry-form" -> check(path, answer, pages.forms.entry(asked["transaction_id"], asked - "transaction_id")!!)
            where == "views/account-form" -> check(path, answer, pages.books.account(asked["account_id"])!!)
            where == "views/category-form" -> check(path, answer, pages.books.category(asked["category_id"], asked["root"].orEmpty())!!)
            where.startsWith("envelopes/") -> check(path, answer, pages.books.envelope(last)!!)
            where == "tags/suggestions" -> check(path, answer, pages.books.tags(asked["payee"].orEmpty()))
            where == "categories/" -> check(path, open(answer), pages.forms.categories(asked.getValue("kind")))
            where == "transactions/payee-suggestions" -> check(path, answer, pages.forms.suggestions(asked["payee"].orEmpty(), contactsOnly = false))
            else -> {
                fail("$path is not compared")
                false
            }
        }
    }

    private fun example(name: String) {
        val example = json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "$name.json").readText()).jsonObject
        val ledger = ledger(example)
        val exports = example.getValue("exports").jsonObject.mapValues { (_, lines) -> lines.jsonArray.joinToString("\n") { it.jsonPrimitive.content } }
        val made = Export(ledger, LocalDate.parse(exports.getValue("ledger").lineSequence().first().substringAfterLast(' ')))
        assertEquals("$name.csv", "\uFEFF" + exports["csv"], made.csv())
        assertEquals("$name.ledger", exports["ledger"], made.journal())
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
    fun newContact() = example("new-contact")

    @Test
    fun cards() = example("cards")

    @Test
    fun household() = example("household")

    @Test
    fun many() = example("many")
}
