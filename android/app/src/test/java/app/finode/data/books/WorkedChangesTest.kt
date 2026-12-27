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
        when (action) {
            is AddAccount, is ChangeAccount, is CloseAccount, is ReopenAccount, is DeleteAccount,
            is AddCategory, is ChangeCategory, is RemoveCategory, is ReopenCategory,
            -> {
                put("account", rows.accounts.firstOrNull { it.id == action.id }?.let(::account) ?: JsonNull)
                put("entry", rows.entry((action as? AddAccount)?.entryId ?: (action as? ChangeAccount)?.entryId))
                return@buildJsonObject
            }
            is AddEnvelope, is ChangeEnvelope, is RemoveEnvelope, is MergeEnvelope -> {
                val days = rows.moves.associate { it.id to it.date }
                val kept = (action as? MergeEnvelope)?.into ?: action.id
                put("closing", rows.moves.firstOrNull { it.id == (action as? RemoveEnvelope)?.moveId }?.let { rows.move(it) } ?: JsonNull)
                put("envelope", rows.envelopes.firstOrNull { it.id == action.id }?.let {
                    JsonObject(mapOf("name" to text(it.name), "details" to text(it.details), "closed_on" to text(it.closedOn)))
                } ?: JsonNull)
                put("legs", sorted(rows.legs.filter { it.envelopeId == kept }.map { listOf(days.getValue(it.moveId), it.amount) }))
                put("moves", JsonPrimitive(days.size))
                return@buildJsonObject
            }
            else -> {}
        }
        val names = rows.tags.associate { it.id to it.name }
        if (action is OnBooks) { // a tag
            put("on", sorted(rows.entryTags.map { listOf(names.getValue(it.tagId), it.entryId) }))
            put("tags", texts(names.values.toList()))
            return@buildJsonObject
        }
        put("entry", rows.entry(action.id))
        put("related_to_it", texts(rows.entries.filter { it.relatedId == action.id }.map { it.id }))
        put("tags", texts(names.values.toList()))
    }

    private fun texts(all: List<String>) = JsonArray(all.sorted().map(::JsonPrimitive))

    private fun Rows.entry(id: String?): JsonElement {
        val names = tags.associate { it.id to it.name }
        val entry = entries.firstOrNull { it.id == id } ?: return JsonNull
        return buildJsonObject {
            put("comment", text(entry.comment))
            put("date", text(entry.date))
            put("lines", sorted(lines.filter { it.entryId == entry.id }.map { listOf(it.accountId, it.side, it.amount, it.postedOn) }))
            put("moves", buildJsonArray { moves.filter { it.entryId == entry.id }.forEach { add(move(it)) } })
            put("payee", text(entry.payee))
            put("related_id", text(entry.relatedId))
            put("tags", texts(entryTags.filter { it.entryId == entry.id }.map { names.getValue(it.tagId) }))
        }
    }

    private fun account(row: AccountRow) = buildJsonObject {
        put("bill_rounding", text(row.billRounding))
        put("closed_on", text(row.closedOn))
        put("details", text(row.details))
        put("due_day", row.dueDay?.let(::JsonPrimitive) ?: JsonNull)
        put("icon", text(row.icon))
        put("name", text(row.name))
        put("parent_id", text(row.parentId))
        put("statement_day", row.statementDay?.let(::JsonPrimitive) ?: JsonNull)
        put("tint", text(row.tint))
        put("type", text(row.type))
    }

    @Test
    fun `every change does what it does on the server`() {
        val example = json.parseToJsonElement(File(folder, "changes.json").readText()).jsonObject
        val today = example.getValue("today").jsonPrimitive.content
        var rows = rows()
        var now = Instant.parse("2026-09-10T06:00:00Z")
        val steps = example.getValue("steps").jsonArray.map { it.jsonObject }
        assertTrue("nothing to compare", steps.size > 90)
        for (step in steps) {
            val about = step.getValue("about").jsonPrimitive.content
            val asked = step.getValue("action").jsonObject
            // What only a phone says, the examples leave out.
            val phones = mapOf("based_on" to JsonPrimitive(1), "opening_id" to JsonPrimitive("unused"))
            val action = json.decodeFromJsonElement(Action.serializer(), JsonObject(phones + asked))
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
