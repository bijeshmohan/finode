package app.finode.books

import app.finode.api.ApiError
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.KSerializer
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.math.BigDecimal
import java.time.LocalDate
import java.util.concurrent.atomic.AtomicInteger

/** A page of the server's change feed, `GET /api/sync` (docs/developer/reference/sync.md). */
@Serializable
data class SyncPage(
    val epoch: String,
    val revision: Long,
    val reset: Boolean,
    val more: Boolean,
    val today: String,
    val rows: Map<String, List<JsonObject>> = emptyMap(),
    val deleted: Map<String, List<String>> = emptyMap(),
    val totals: SyncTotals? = null,
)

/** What the copy must come to: debits less credits per account and what each envelope holds, every date included. */
@Serializable
data class SyncTotals(val accounts: Map<String, String> = emptyMap(), val envelopes: Map<String, String> = emptyMap())

/** Where a copy stands: the server's run of revisions, how far into it, and the days (the server's and the phone's) of
 * the last sync. */
data class Mark(val epoch: String, val revision: Long, val today: String, val phoneDay: String)

/** One row as the server sent it, whole: a column this version of the app does not read is still there for the next. */
data class StoredRow(val table: String, val key: String, val body: String)

data class Stored(val mark: Mark, val rows: List<StoredRow>)

/** Everything one sync changed: written all together or not at all. */
data class Change(val mark: Mark, val startOver: Boolean, val rows: List<StoredRow>, val deleted: List<Pair<String, String>>)

/** Where the copy is kept between launches. */
interface Shelf {
    fun read(): Stored?
    fun write(change: Change)
    fun clear()
}

/** The phone's own copy of the person's books: kept on [shelf], in memory as a [Ledger], and brought up to date from the
 * server's change feed by [sync]. Pages are worked out from [pages] with no network. */
class Copy(
    private val shelf: Shelf,
    private val phoneDay: () -> LocalDate = LocalDate::now,
    private val clock: () -> Long = System::currentTimeMillis,
    private val fetch: suspend (epoch: String?, after: Long) -> SyncPage,
) {
    /** The books at one revision. */
    private class State(val mark: Mark, val tables: Tables, private val worked: Lazy<Ledger> = lazy { Ledger(tables.rows()) }) {
        val ledger: Ledger get() = worked.value

        /** The same books, further on: nothing in them changed. */
        fun moved(mark: Mark) = State(mark, tables, worked)
    }

    /** One sync at a time. What is kept ([state], the shelf) changes only inside `synchronized`, which never waits for
     * the network, so a page opens while a sync is under way. */
    private val syncing = Mutex()
    private var opened = false
    @Volatile private var state: State? = null

    /** Goes up when the person signs out: a sync still under way then keeps nothing. */
    @Volatile private var owner = 0

    // The pages of a download that was cut off, to carry on from, and where it began.
    private var arrived: List<SyncPage> = emptyList()
    private var arrivedFrom: Pair<String, Long>? = null

    // How often the books were changed from this phone, and how much of that the last sync had seen.
    private val touched = AtomicInteger()
    private var seen = -1
    private var syncedAt = 0L

    // The server's own totals disagreed with books just downloaded: its pages are used until the app starts again.
    private var distrusted = false

    /** Something was saved on the server from this phone: the next page waits for it to come back. */
    fun touch() {
        touched.incrementAndGet()
    }

    /** What works the pages out, or null while the phone has no copy yet. Reads the shelf the first time. */
    fun pages(): Pages? = current()?.let { Pages(it.ledger, today(it.mark)) }

    /** How far the copy has come; null while there is none. */
    val revision: Pair<String, Long>? get() = current()?.mark?.let { it.epoch to it.revision }

    @Synchronized
    private fun current(): State? {
        if (!opened) {
            opened = true
            // A copy that cannot be read is no copy: the next sync downloads the books again.
            state = runCatching { shelf.read()?.let { State(it.mark, Tables.of(it.rows)) } }.getOrNull()
        }
        return state
    }

    /** The server's day; once the phone's day has moved on since the last sync, whichever is later. */
    private fun today(mark: Mark): LocalDate {
        val told = LocalDate.parse(mark.today)
        val now = phoneDay()
        return if (now.toString() == mark.phoneDay) told else maxOf(told, now)
    }

    /** Brings the copy up to date unless it just was. A server that cannot be reached, or has no feed, is no failure:
     * the pages then come from what there is. */
    suspend fun freshen() {
        try {
            sync(force = false)
        } catch (e: ApiError) {
            if (!e.offline && e.status !in SERVER_CANNOT) throw e
        }
    }

    suspend fun sync(force: Boolean = true) = syncing.withLock {
        val from = current()
        val whose = owner
        val asked = touched.get()
        if (distrusted || (!force && from != null && seen >= asked && clock() - syncedAt < FRESH_MS)) return@withLock
        // A copy that does not come to the server's totals is thrown away and the books downloaded again.
        if (!bring(from, whose) && !(from != null && bring(null, whose))) {
            distrusted = true
            keep(whose, null)
        }
        seen = asked
        syncedAt = clock()
    }

    /** Reads what changed since `from` (everything, for none) and keeps it. False when the result is not what the
     * server says it must be; nothing is kept then. */
    private suspend fun bring(from: State?, whose: Int): Boolean {
        val began = from?.mark?.let { it.epoch to it.revision }
        if (arrivedFrom != began) arrived = emptyList()
        arrivedFrom = began
        while (arrived.lastOrNull()?.more != false) {
            val last = arrived.lastOrNull()
            val page = fetch(last?.epoch ?: began?.first, last?.revision ?: began?.second ?: 0)
            // Another run of revisions began in between: what came before belongs to books that are gone.
            arrived = if (page.reset) listOf(page) else arrived + page
        }
        val pages = arrived
        arrived = emptyList()
        val end = pages.last()
        val mark = Mark(end.epoch, end.revision, end.today, phoneDay().toString())
        val change = change(mark, startOver = from == null || pages.first().reset, pages)
        val tables = (if (from == null || change.startOver) Tables() else from.tables).with(change)
        if (end.totals != null && !tables.comeTo(end.totals)) return false
        if (mark == from?.mark) return true
        keep(whose, change, if (tables === from?.tables) from.moved(mark) else State(mark, tables))
        return true
    }

    /** Writes a change and shows it, or drops the copy (no change); nothing once the person has signed out. */
    @Synchronized
    private fun keep(whose: Int, change: Change?, next: State? = null) {
        if (whose != owner) return
        if (change == null) shelf.clear() else shelf.write(change)
        state = next
    }

    /** Signing out: nothing of the person's stays. */
    @Synchronized
    fun forget() {
        owner++
        opened = true
        state = null
        distrusted = false
        touch()
        shelf.clear()
    }

    /** The pages as one change: a row that came twice counts as it came last. */
    private fun change(mark: Mark, startOver: Boolean, pages: List<SyncPage>): Change {
        val rows = linkedMapOf<Pair<String, String>, StoredRow>()
        val deleted = linkedSetOf<Pair<String, String>>()
        for (page in pages) {
            for ((table, changed) in page.rows) for (row in changed) {
                val key = table to keyOf(table, row)
                rows[key] = StoredRow(table, key.second, row.toString())
                deleted -= key
            }
            for ((table, keys) in page.deleted) for (key in keys) {
                rows -= table to key
                deleted += table to key
            }
        }
        return Change(mark, startOver, rows.values.toList(), deleted.toList())
    }

    companion object {
        /** A copy younger than this, with nothing saved since, needs no asking. */
        private const val FRESH_MS = 30_000L

        /** A server without the feed, or one that is busy: the page is shown from what there is. */
        private val SERVER_CANNOT = setOf(404, 408, 429, 500, 502, 503, 504)

        /** The feed's key of a row: its id without hyphens; a tag on an entry has both ids, the profile (one) none. */
        internal fun keyOf(table: String, row: JsonObject): String {
            fun id(name: String) = row.getValue(name).jsonPrimitive.content.replace("-", "")
            return when (table) {
                "profiles" -> "profile"
                "transaction_tags" -> id("transaction_id") + ":" + id("tag_id")
                else -> id("id")
            }
        }
    }
}

/** The pages the phone works out itself. */
class Pages(ledger: Ledger, val today: LocalDate) {
    val accounts = AccountPages(ledger, today)
    val lists = ListPages(ledger, today)
    val envelopes = EnvelopePages(ledger, today)
    val sorting = SortingPages(ledger, today, envelopes)
    val people = PeoplePages(ledger)
    val entries = EntryPages(ledger, today, sorting)
}

/** The rows the pages read, by table and key. Never changed once made. */
internal class Tables(private val tables: Map<String, Map<String, Any>> = emptyMap()) {
    @Suppress("UNCHECKED_CAST")
    private fun <T> all(table: String): List<T> = tables[table].orEmpty().values.toList() as List<T>

    fun rows() = Rows(
        profile = all<ProfileRow>("profiles").firstOrNull() ?: ProfileRow(),
        accounts = all("accounts"),
        entries = all("transactions"),
        lines = all("postings"),
        tags = all("tags"),
        entryTags = all("transaction_tags"),
        envelopes = all("envelopes"),
        moves = all("moves"),
        legs = all("legs"),
        contacts = all("contacts"),
        dealings = all("dealings"),
        obligations = all("obligations"),
        settlements = all("settlements"),
        splits = all("splits"),
        shares = all("shares"),
    )

    fun with(change: Change): Tables {
        if (change.rows.isEmpty() && change.deleted.isEmpty()) return this
        val next = tables.mapValuesTo(mutableMapOf()) { (_, rows) -> rows }
        for ((table, rows) in change.rows.groupBy { it.table }) {
            val read = READ[table] ?: continue
            next[table] = next[table].orEmpty() + rows.associate { it.key to json.decodeFromString(read, it.body) }
        }
        for ((table, gone) in change.deleted.groupBy({ it.first }, { it.second })) {
            next[table]?.let { next[table] = it - gone.toSet() }
        }
        return Tables(next)
    }

    /** Whether every account and envelope comes to what the server says, to the last paisa. */
    fun comeTo(totals: SyncTotals): Boolean =
        same(totals.accounts, all<LineRow>("postings").map { it.accountId to BigDecimal(it.amount).let { a -> if (it.debit) a else a.negate() } }) &&
            same(totals.envelopes, all<LegRow>("legs").map { it.envelopeId to BigDecimal(it.amount) })

    private fun same(theirs: Map<String, String>, moved: List<Pair<String, BigDecimal>>): Boolean {
        val ours = HashMap<String, BigDecimal>()
        for ((id, amount) in moved) ours.merge(id, amount, BigDecimal::add)
        return (ours.keys + theirs.keys).all { id ->
            (ours[id] ?: BigDecimal.ZERO).compareTo(theirs[id]?.let(::BigDecimal) ?: BigDecimal.ZERO) == 0
        }
    }

    companion object {
        private val json = Json { ignoreUnknownKeys = true }

        /** The tables the pages read: all the feed has. One a newer server adds is kept on the shelf as it came. */
        private val READ: Map<String, KSerializer<out Any>> = mapOf(
            "profiles" to ProfileRow.serializer(),
            "accounts" to AccountRow.serializer(),
            "transactions" to EntryRow.serializer(),
            "postings" to LineRow.serializer(),
            "tags" to TagRow.serializer(),
            "transaction_tags" to EntryTagRow.serializer(),
            "envelopes" to EnvelopeRow.serializer(),
            "moves" to MoveRow.serializer(),
            "legs" to LegRow.serializer(),
            "contacts" to ContactRow.serializer(),
            "dealings" to DealingRow.serializer(),
            "obligations" to ObligationRow.serializer(),
            "settlements" to SettlementRow.serializer(),
            "splits" to SplitRow.serializer(),
            "shares" to ShareRow.serializer(),
        )

        fun of(rows: List<StoredRow>): Tables = Tables(
            rows.groupBy { it.table }.mapNotNull { (table, kept) ->
                READ[table]?.let { read -> table to kept.associate { it.key to json.decodeFromString(read, it.body) as Any } }
            }.toMap(),
        )
    }
}
