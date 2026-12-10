package app.finode.api

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import java.io.File
import java.util.UUID

/** An entry saved on the phone while there was no network, waiting to be sent. [id] is its idempotency key: the server
 * records it once however often it is sent. [title], [amount] and [kind] are what the waiting list shows; [problem] is
 * the server's reason when it refused the entry (nothing is sent again until the person tries again or deletes it). */
@Serializable
data class Pending(
    val id: String,
    val form: EntryForm,
    val title: String,
    val amount: String,
    val kind: String,
    val problem: String? = null,
)

@Serializable
private data class OutboxFile(val owner: String? = null, val items: List<Pending> = emptyList())

/** The entries saved while offline, oldest first, kept in a file in the app's own storage until the server has them.
 * They are sent in order when the network returns (by the app, or by [OutboxWorker] while the app is closed). */
class Outbox(private val file: File) {
    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false; encodeDefaults = true }
    private val lock = Mutex()
    private var owner: String? = null
    private val state = MutableStateFlow<List<Pending>>(emptyList())

    /** What is waiting, oldest first. */
    val items: StateFlow<List<Pending>> = state

    init {
        val saved = runCatching { json.decodeFromString(OutboxFile.serializer(), file.readText()) }.getOrNull()
        owner = saved?.owner
        state.value = saved?.items.orEmpty()
    }

    @Synchronized
    private fun store(items: List<Pending>) {
        state.value = items
        file.parentFile?.mkdirs()
        val partial = File(file.path + ".part")
        partial.writeText(json.encodeToString(OutboxFile.serializer(), OutboxFile(owner, items)))
        if (!partial.renameTo(file)) partial.delete()
    }

    /** Keeps an entry to send later. */
    fun add(form: EntryForm, title: String, amount: String, kind: String) {
        store(state.value + Pending(UUID.randomUUID().toString(), form, title, amount, kind))
    }

    fun remove(id: String) = store(state.value.filterNot { it.id == id })

    /** Sends a refused entry again on the next sync (after the person fixed what was wrong, an account reopened…). */
    fun retry(id: String) = store(state.value.map { if (it.id == id) it.copy(problem = null) else it })

    /** The person signed in: entries someone else left on this phone are not theirs to send. */
    fun claim(email: String?) {
        if (email == null || email == owner) return
        val keep = if (owner == null) state.value else emptyList()
        owner = email
        store(keep)
    }

    /** Signing out on purpose leaves nothing behind for the next person. */
    fun clear() {
        owner = null
        store(emptyList())
    }

    /** Sends what is waiting, oldest first, each with its own key, so a send whose answer was lost is never recorded
     * twice. Stops at the first network failure (the rest wait for the next time); an entry the server refuses keeps
     * its reason and is skipped. Returns how many the server now has. */
    suspend fun sync(api: Api): Int = lock.withLock {
        var sent = 0
        for (item in state.value.filter { it.problem == null }) {
            try {
                api.saveEntry(item.form, key = item.id)
                remove(item.id)
                sent++
            } catch (e: ApiError) {
                // Only a refusal of the entry itself is kept with it; anything else (no network, signed out, the
                // server busy) leaves the rest waiting for the next time.
                if (e.status !in 400..499 || e.status in listOf(401, 408, 429)) break
                store(state.value.map { if (it.id == item.id) it.copy(problem = e.message) else it })
            }
        }
        sent
    }
}
