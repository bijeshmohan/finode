package app.finode.data.books

import java.io.File
import java.time.Instant
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

/** shared/examples/worked: each set of books with the backup file the server makes of it. The phone writes the same file, and
 * the books it reads from one are the same books again. */
class BackupTest {
    private val now = Instant.parse("2026-12-27T04:00:00Z")

    /** Without what a phone doesn't keep, whatever the order, and amounts as numbers. */
    private fun plain(value: JsonElement, key: String = ""): Any? = when (value) {
        is JsonObject -> (value - setOf("book", "external_id", "source_url", "exported_at", "allocations"))
            .mapValues { plain(it.value, it.key) }.filterValues { it != null }.toSortedMap()
        is JsonArray -> value.map { plain(it) }.let { all -> if (key == "account_type_order") all else all.sortedBy { it.toString() } }
        JsonNull -> null
        is JsonPrimitive -> when {
            key.endsWith("amount") || key == "share_value" -> value.content.toBigDecimal().stripTrailingZeros().toPlainString()
            key == "archived_at" -> value.content.take("2026-01-01T00:00:00".length) // SQLite drops the rest
            else -> value.content
        }
    }

    private fun plain(text: String) = plain(Json.parseToJsonElement(text))

    /** Part by part, so what differs is said and not the whole file. */
    private fun same(name: String, server: Any?, mine: Any?) {
        val (theirs, ours) = (server as Map<*, *>) to (mine as Map<*, *>)
        assertEquals(name, theirs.keys, ours.keys)
        for ((part, held) in theirs) {
            val had = ours[part]
            if (held is List<*> && had is List<*>) assertEquals("$name: $part", held - had.toSet() to had - held.toSet(), emptyList<Any>() to emptyList<Any>())
            assertEquals("$name: $part", held, had)
        }
    }

    /** finode's own accounts and envelopes are made anew: called by their names here. */
    private fun named(rows: Rows, text: String): String {
        val own = rows.accounts.filter { it.parentId == null }.map { it.id to it.name } +
            rows.envelopes.filter { it.systemKey != null }.map { it.id to it.name }
        return own.fold(text) { all, (id, name) -> all.replace(id, name) }
    }

    private fun budget(rows: Rows): List<String> {
        val legs = rows.legs.groupBy { it.moveId }
        return rows.moves.map { move ->
            val parts = legs.getValue(move.id).map { "${named(rows, it.envelopeId)} ${it.amount.toBigDecimal().stripTrailingZeros().toPlainString()}" }
            "${move.entryId} ${move.date} ${parts.sorted()}"
        }.sorted()
    }

    @Test
    fun `a backup file is the server's, and holds the books`() {
        for (name in listOf("new-contact", "cards", "household", "many")) {
            val example = Json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "$name.json").readText()).jsonObject
            val server = example.getValue("backup").toString()
            val rows = workedRows(name)
            same(name, plain(server), plain(rows.backup(now).text()))
            val again = Backup.read(server).rows(now)
            same(name, plain(named(rows, server)), plain(named(again, again.backup(now).text())))
            assertEquals(name, budget(rows), budget(again))
            assertEquals(name, rows.accounts.mapNotNull { it.systemKey }.toSet(), again.accounts.mapNotNull { it.systemKey }.toSet())
        }
    }

    @Test
    fun `a file that can't be read says why`() {
        fun said(text: String) = assertThrows(Refused::class.java) { Backup.read(text).rows(now) }.message
        val good = workedRows("household").backup(now)
        for (text in listOf("not json", "{}", """{"format":"finode-backup","version":10}""")) assertEquals("This is not a finode backup file.", said(text))
        assertEquals("This backup is from a newer finode. Update the app, then try again.", said(good.copy(version = 11).text()))
        assertEquals("This backup is from an older finode, which this app can't read.", said(good.copy(version = 9).text()))
        assertEquals("This backup file is damaged: something in it is missing.", said(good.copy(envelopes = emptyList()).text()))
        val uneven = good.transactions.map { it.copy(postings = it.postings.take(1)) }
        assertEquals("This backup file is damaged: an entry in it doesn't add up.", said(good.copy(transactions = uneven).text()))
    }
}
