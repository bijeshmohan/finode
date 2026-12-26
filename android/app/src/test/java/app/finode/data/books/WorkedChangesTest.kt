package app.finode.data.books

import java.io.File
import java.math.BigDecimal
import java.time.Instant
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** shared/examples/worked/changes.json: what each change does to the books on the server. Made on the phone's own rows, one
 * after another, each must come to the same, and be refused in the same words. */
class WorkedChangesTest {
    private val json = Json { ignoreUnknownKeys = true; classDiscriminator = "do" }
    private val folder = File(System.getProperty("finode.worked")!!)

    private fun rows(): Rows {
        val found = json.parseToJsonElement(File(folder, "household.json").readText()).jsonObject.getValue("rows").jsonObject
        val stored = found.flatMap { (table, all) ->
            all.jsonArray.map { StoredRow(table, Copy.keyOf(table, it.jsonObject), it.toString()) }
        }
        return Tables.of(stored).rows()
    }

    private fun text(value: String?): JsonElement = value?.let(::JsonPrimitive) ?: JsonNull

    private fun Rows.move(move: MoveRow) = buildJsonObject {
        put("date", text(move.date))
        put("legs", sorted(legs.filter { it.moveId == move.id }.map { listOf(it.envelopeId, it.amount) }))
        put("note", text(move.note))
    }

    private fun sorted(all: List<List<String?>>): JsonArray =
        buildJsonArray { all.sortedBy { it.joinToString("|") }.forEach { one -> add(buildJsonArray { one.forEach { add(text(it)) } }) } }

    private fun after(rows: Rows, action: Action): JsonObject = buildJsonObject {
        if (action is MoveMoney) {
            put("move", rows.moves.firstOrNull { it.id == action.id }?.let { rows.move(it) } ?: JsonNull)
            return@buildJsonObject
        }
        val names = rows.tags.associate { it.id to it.name }
        fun texts(all: List<String>) = JsonArray(all.sorted().map(::JsonPrimitive))
        val entry = rows.entries.firstOrNull { it.id == action.id }
        put("entry", if (entry == null) JsonNull else buildJsonObject {
            put("comment", text(entry.comment))
            put("date", text(entry.date))
            put("lines", sorted(rows.lines.filter { it.entryId == entry.id }.map { listOf(it.accountId, it.side, it.amount, it.postedOn) }))
            put("moves", buildJsonArray { rows.moves.filter { it.entryId == entry.id }.forEach { add(rows.move(it)) } })
            put("payee", text(entry.payee))
            put("related_id", text(entry.relatedId))
            put("tags", texts(rows.entryTags.filter { it.entryId == entry.id }.map { names.getValue(it.tagId) }))
        })
        put("related_to_it", texts(rows.entries.filter { it.relatedId == action.id }.map { it.id }))
        put("tags", texts(names.values.toList()))
    }

    @Test
    fun `every change does what it does on the server`() {
        val example = json.parseToJsonElement(File(folder, "changes.json").readText()).jsonObject
        val today = example.getValue("today").jsonPrimitive.content
        var rows = rows()
        var now = Instant.parse("2026-09-10T06:00:00Z")
        val steps = example.getValue("steps").jsonArray.map { it.jsonObject }
        assertTrue("nothing to compare", steps.size > 30)
        for (step in steps) {
            val about = step.getValue("about").jsonPrimitive.content
            val asked = step.getValue("action").jsonObject
            val based = if (asked.getValue("do").jsonPrimitive.content in setOf("record", "move")) asked else JsonObject(asked + ("based_on" to JsonPrimitive(1)))
            val action = json.decodeFromJsonElement(Action.serializer(), based)
            now = now.plusSeconds(1)
            val refused = try {
                rows = rows.with(action, now, today)
                null
            } catch (e: Refused) {
                e.message
            }
            assertEquals(about, step.getValue("refused").jsonPrimitive.contentOrNull, refused)
            assertEquals(about, step.getValue("after"), after(rows, action))
            assertTrue("$about: the budget's moves add up to zero", rows.legs.groupBy { it.moveId }.values.all { legs -> legs.sumOf { BigDecimal(it.amount) }.signum() == 0 })
        }
    }
}
