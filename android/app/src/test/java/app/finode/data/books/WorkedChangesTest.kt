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

internal fun workedExample(name: String): JsonObject = Json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "$name.json").readText()).jsonObject

/** The rows of a worked example's books. */
internal fun workedRows(name: String): Rows {
    val stored = workedExample(name).getValue("rows").jsonObject.flatMap { (table, all) ->
        all.jsonArray.map { StoredRow(table, Copy.keyOf(table, it.jsonObject), it.toString()) }
    }
    return Tables.of(stored).rows()
}

/** shared/examples/worked/changes.json: what each change does to the books on the server. Made on the phone's own rows, one
 * after another, each must come to the same, and be refused in the same words. */
class WorkedChangesTest {
    private val json = Json { ignoreUnknownKeys = true; classDiscriminator = "do" }
    private val folder = File(System.getProperty("finode.worked")!!)

    private fun text(value: String?): JsonElement = value?.let(::JsonPrimitive) ?: JsonNull

    private fun Rows.move(move: MoveRow) = buildJsonObject {
        put("date", text(move.date))
        put("legs", sorted(legs.filter { it.moveId == move.id }.map { listOf(it.envelopeId, it.amount) }))
        put("note", text(move.note))
    }

    private fun sorted(all: List<List<String?>>): JsonArray =
        buildJsonArray { all.sortedBy { it.joinToString("\u0000") }.forEach { one -> add(buildJsonArray { one.forEach { add(text(it)) } }) } }

    /** A phone leaves out what the person did not change, so it clears a detail with an empty text, not with null. */
    private fun cleared(action: JsonObject): Map<String, JsonElement> {
        if (action.getValue("do").jsonPrimitive.content !in setOf("change_contact", "change_opening")) return emptyMap()
        return mapOf("change" to JsonObject(action.getValue("change").jsonObject.mapValues { if (it.value is JsonNull) JsonPrimitive("") else it.value }))
    }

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
        when (action) {
            is ChangeSettings -> {
                put("profile", buildJsonObject {
                    put("currency", text(rows.profile.currency))
                    put("first_name", text(rows.profile.firstName))
                    put("last_name", text(rows.profile.lastName))
                    put("types", text(rows.profile.accountTypeOrder))
                })
                return@buildJsonObject
            }
            is AddContact, is ChangeContact, is ArchiveContact, is RestoreContact, is RemoveContact -> return@buildJsonObject
            else -> {}
        }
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
        val owners = accounts.filter { it.contactId != null }.associate { it.id to "${it.type}:${it.contactId}" }
        return buildJsonObject {
            put("comment", text(entry.comment))
            put("date", text(entry.date))
            put("lines", sorted(lines.filter { it.entryId == entry.id }.map { listOf(owners[it.accountId] ?: it.accountId, it.side, it.amount, it.postedOn) }))
            put("moves", buildJsonArray { moves.filter { it.entryId == entry.id }.forEach { add(move(it)) } })
            put("payee", text(entry.payee))
            put("related_id", text(entry.relatedId))
            splits.firstOrNull { it.entryId == entry.id }?.let { split -> put("split", split(split)) }
            put("tags", texts(entryTags.filter { it.entryId == entry.id }.map { names.getValue(it.tagId) }))
        }
    }

    /** How a bill is shared. */
    private fun Rows.split(split: SplitRow) = buildJsonObject {
        put("date", text(split.date))
        put("description", text(split.description))
        put("shares", sorted(shares.filter { it.splitId == split.id }.map { listOf(it.contactId.orEmpty(), it.amount, it.value) }))
        put("split_method", text(split.method))
        put("total", text(split.total))
    }

    /** Everyone, by id: who they are, their accounts, what is owed and what it came from. */
    private fun contacts(rows: Rows): Map<String, JsonObject> {
        val evened = rows.dealings.filter { it.purpose == "netoff" }.mapTo(mutableSetOf()) { it.entryId }
        val dates = rows.entries.associate { it.id to it.date }
        fun entry(id: String) = if (id in evened) "evened" else id
        fun debt(o: ObligationRow) = listOf(o.direction, if (o.outside) "outside" else "inside", o.sourceType, entry(o.entryId))
        return rows.contacts.associate { contact ->
            val owed = rows.obligations.filter { it.contactId == contact.id }.associateBy { it.id }
            contact.id to buildJsonObject {
                put("accounts", sorted(rows.accounts.filter { it.contactId == contact.id }.map { listOf(it.type, it.name) }))
                put("cleared", sorted(rows.settlements.mapNotNull { s -> owed[s.obligationId]?.let { debt(it) + entry(s.entryId) + dates[s.entryId] + s.amount } }))
                put("done", sorted(rows.dealings.filter { it.contactId == contact.id }.map { listOf(it.purpose, it.direction, entry(it.entryId)) }))
                put("is", buildJsonObject {
                    put("archived", JsonPrimitive(contact.archivedAt != null))
                    put("email", text(contact.email))
                    put("name", text(contact.name))
                    put("notes", text(contact.notes))
                    put("phone", text(contact.phone))
                })
                put("owed", sorted(owed.values.map { debt(it) + it.amount }))
            }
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
        var rows = workedRows("household")
        var now = Instant.parse("2026-09-10T06:00:00Z")
        val steps = example.getValue("steps").jsonArray.map { it.jsonObject }
        assertTrue("nothing to compare", steps.size > 150)
        var known = contacts(rows)
        for (step in steps) {
            val about = step.getValue("about").jsonPrimitive.content
            val asked = step.getValue("action").jsonObject
            // What only a phone says, the examples leave out.
            val phones = mapOf("based_on" to JsonPrimitive(1), "opening_id" to JsonPrimitive("unused"))
            val action = json.decodeFromJsonElement(Action.serializer(), JsonObject(phones + asked + cleared(asked)))
            now = now.plusSeconds(1)
            val refused = try {
                rows = rows.with(action, now, today)
                null
            } catch (e: Refused) {
                e.message
            }
            assertEquals(about, step.getValue("refused").jsonPrimitive.contentOrNull, refused)
            val contacts = contacts(rows)
            val others = (contacts.keys + known.keys).filter { contacts[it] != known[it] }.associateWith { contacts[it] ?: JsonNull }
            known = contacts
            val expected = step.getValue("after").jsonObject
            assertEquals(about, JsonObject(expected - "contacts"), after(rows, action))
            assertEquals("$about: contacts", expected["contacts"]?.jsonObject.orEmpty(), others)
            assertTrue("$about: the budget's moves add up to zero", rows.legs.groupBy { it.moveId }.values.all { legs -> legs.sumOf { BigDecimal(it.amount) }.signum() == 0 })
        }
    }
}
