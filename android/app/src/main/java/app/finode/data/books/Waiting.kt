package app.finode.data.books

import java.time.Instant
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/** A change made on this phone, from the moment it is made until the copy of the books has come back with it. [key]
 * names it to the server, which makes it once however often it is sent. */
@Serializable
data class Waiting(
    val key: String,
    val action: Action,
    /** When it was made, and the day that was. */
    val made: String,
    val today: String,
    /** The server has it, as of this revision. It stays on the pages until the copy has come that far. */
    val saved: Long? = null,
    /** The server would not make it: the person decides. */
    val stuck: Stuck? = null,
)

private val OLD_ACTIONS = listOf("add", "change", "archive", "restore", "remove").associate { "${it}_person" to "${it}_contact" }

/** A change as it was written down, in today's words: until 2026-12-27 a contact was called a person. What waited when the
 * app was updated would otherwise be unreadable, and so lost. */
internal fun asCalledNow(waiting: JsonElement): JsonElement {
    val action = (waiting as? JsonObject)?.get("action") as? JsonObject ?: return waiting
    fun JsonObject.renamed(vararg names: Pair<String, String>) = JsonObject(mapKeys { (key, _) -> names.toMap()[key] ?: key })
    val now = action.renamed("person" to "contact", "person_id" to "contact_id").toMutableMap()
    (now["do"] as? JsonPrimitive)?.let { OLD_ACTIONS[it.content] }?.let { now["do"] = JsonPrimitive(it) }
    val form = now["form"] as? JsonObject
    val share = form?.get("share") as? JsonObject
    if (share != null) now["form"] = JsonObject(form + ("share" to share.renamed("people" to "contacts")))
    return JsonObject(waiting + ("action" to JsonObject(now)))
}

@Serializable
data class Stuck(val why: Why, val reason: String? = null)

/** Refused: the rules say no. Clash: the entry was changed somewhere else meanwhile. Gone: what it changes was deleted (or
 * merged into another) there. */
@Serializable
enum class Why { REFUSED, CLASH, GONE }

/** One change, as `POST /api/sync` takes it, and what became of it. */
@Serializable
data class SyncSend(val epoch: String, val key: String, val action: Action)

@Serializable
data class SyncSent(
    val status: String,
    val revision: Long? = null,
    val reason: String? = null,
    /** Where the books stood just before it was made: from there to [revision] is this change and nothing else. */
    val before: Long? = null,
)

/** What the pages show: everything but what is stuck, what was done after it to the same thing, and what names something
 * that is not there because of it (spending from an account that could not be added). */
internal fun List<Waiting>.live(): List<Waiting> {
    val held = mutableSetOf<String>()
    val missing = mutableSetOf<String>()
    return filter {
        val action = it.action
        if (it.stuck != null || action.names.any(missing::contains)) held += action.id
        if (action.id in held && action.adds) missing += action.id
        action.id !in held
    }
}

/** What is to be sent, oldest first. */
internal fun List<Waiting>.unsent(): List<Waiting> = live().filter { it.saved == null }

/** The books with what is waiting made on top. One the books no longer allow (an account closed on the web since) shows
 * nothing until the server has said why. */
internal fun Rows.with(waiting: List<Waiting>): Rows = waiting.live().fold(this) { rows, one ->
    try {
        rows.with(one.action, Instant.parse(one.made), one.today)
    } catch (_: Exception) {
        rows // whatever is wrong with it, the pages must still open
    }
}

/** The server's answer to one of them. */
internal fun List<Waiting>.answered(key: String, answer: SyncSent): List<Waiting> {
    val sent = firstOrNull { it.key == key } ?: return this
    if (answer.status == "done") {
        val revision = answer.revision ?: 0
        val before = answer.before
        return map {
            val action = it.action
            when {
                it.key == key -> it.copy(saved = revision)
                // What was done next to the same entry was done to what this one made of it.
                action is OnEntry && action.id == sent.action.id && it.saved == null ->
                    it.copy(action = action.basedOn(maxOf(action.basedOn, revision)))
                // One change may touch many entries (an envelope merged, a tag renamed): that is no clash either.
                action is OnEntry && it.saved == null && before != null && action.basedOn in before..<revision ->
                    it.copy(action = action.basedOn(revision))
                else -> it
            }
        }
    }
    val why = when (answer.status) {
        "refused" -> Why.REFUSED
        "clash" -> Why.CLASH
        "gone" -> Why.GONE
        else -> return this
    }
    return map { if (it.key == key) it.copy(stuck = Stuck(why, answer.reason)) else it }
}

/** What still waits once the copy has come to [mark]. When the books [startedAnew] (erased, or put back from a backup),
 * the revisions a change was based on mean nothing any more, so the person decides on what they did to an entry. */
internal fun List<Waiting>.after(mark: Mark, startedAnew: Boolean, entries: () -> Set<String>): List<Waiting> {
    if (!startedAnew) return filterNot { it.saved != null && it.saved <= mark.revision }
    val there by lazy(entries)
    return mapNotNull {
        when {
            it.saved != null -> null
            it.stuck != null || it.action !is OnEntry -> it
            it.action.id in there -> it.copy(stuck = Stuck(Why.CLASH))
            // An entry recorded on this phone and changed before it was sent: both are still to come.
            any { other -> other.action is Record && other.action.id == it.action.id && other.saved == null } -> it
            it.action is DeleteEntry -> null
            else -> it.copy(stuck = Stuck(Why.GONE))
        }
    }
}

/** Without what is stuck on an entry (an account, an envelope…), and what was done after it to the same one. What only
 * names it is sent then: the server says why it cannot be, and the person decides on each. */
internal fun List<Waiting>.without(id: String): List<Waiting> {
    val live = live().toSet()
    return filter { it.action.id != id || it in live }
}

/** The person wants theirs after all: it is sent again, now knowing what the server has. */
internal fun List<Waiting>.again(key: String, revision: Long): List<Waiting> = map {
    if (it.key != key || it.stuck == null) return@map it
    val action = it.action
    it.copy(
        stuck = null,
        action = when {
            it.stuck.why == Why.GONE && action is ChangeEntry -> Record(action.id, action.form)
            it.stuck.why == Why.CLASH && action is OnEntry -> action.basedOn(revision)
            else -> action
        },
    )
}
