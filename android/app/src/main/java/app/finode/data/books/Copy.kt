package app.finode.data.books

import app.finode.data.api.ApiError
import app.finode.data.api.ProfileRead
import app.finode.data.api.RestoreSummary
import java.math.BigDecimal
import java.time.Instant
import java.time.LocalDate
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.KSerializer
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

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

/** Where the copy, and what was done on this phone and waits for the server, are kept between launches. */
interface Shelf {
    fun read(): Stored?
    fun waiting(): List<Waiting>

    /** Whose books these are. */
    var owner: String?

    /** Writes both, or neither: a change of the copy (none: it stays as it is) and all that waits now. */
    fun write(change: Change?, waiting: List<Waiting>)

    /** Drops the copy. What waits stays: the server does not have it yet. */
    fun drop()
    fun clear()
}

/** What the copy asks of the server. */
interface Feed {
    suspend fun read(epoch: String?, after: Long): SyncPage
    suspend fun send(change: SyncSend): SyncSent
}

/** The phone's own copy of the person's books: kept on [shelf], in memory as a [Ledger], and brought up to date from the
 * server's change feed by [sync]. Pages are worked out from [pages] with no network. What the person does is made here
 * first ([make]) and waits its turn to be sent; until the server's rows come back with it, it is made again on top of
 * whatever arrives. */
class Copy(
    private val shelf: Shelf,
    private val phoneDay: () -> LocalDate = LocalDate::now,
    private val clock: () -> Long = System::currentTimeMillis,
    private val feed: Feed,
) {
    /** The server's books at one revision, and as the pages show them: with what waits made on top. */
    private class State(val mark: Mark, val tables: Tables, val shown: Lazy<Rows>, private val worked: Lazy<Ledger>) {
        val ledger: Ledger get() = worked.value

        /** The same books, further on: nothing in them changed. */
        fun moved(mark: Mark) = State(mark, tables, shown, worked)
    }

    private fun state(mark: Mark, tables: Tables, waiting: List<Waiting>): State {
        val shown = lazy { tables.rows().with(waiting) }
        return State(mark, tables, shown, lazy { Ledger(shown.value) })
    }

    /** One sync at a time. What is kept ([state], the shelf) changes only inside `synchronized`, which never waits for
     * the network, so a page opens while a sync is under way. */
    private val syncing = Mutex()
    private var opened = false
    @Volatile private var state: State? = null
    private val queue = MutableStateFlow<List<Waiting>>(emptyList())

    /** What was done on this phone and the copy has not come back with yet, oldest first. */
    val waiting: StateFlow<List<Waiting>> = queue

    /** What the server answered to each change made here, since the app started. */
    private val made = HashMap<String, SyncSent>()

    /** Goes up when the person signs out: a sync still under way then keeps nothing. */
    @Volatile private var visit = 0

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
            // A file that does not open now may open later: what waits in it must not be taken for nothing and written
            // over, so until then the phone has no books.
            queue.value = runCatching { shelf.waiting() }.getOrNull() ?: return null
            opened = true
            // A copy that cannot be read is no copy: the next sync downloads the books again.
            state = runCatching { shelf.read()?.let { state(it.mark, Tables.of(it.rows), queue.value) } }.getOrNull()
        }
        return state
    }

    /** Whether the books are this phone's own: nothing is sent, and nothing waits. */
    val own: Boolean get() = current()?.mark?.epoch == OWN

    /** Starts books that only this phone has. False when it has some already, or can't open what it has: books that
     * can't be read are never written over, since they may be nowhere else. */
    @Synchronized
    fun begin(currency: String): Boolean {
        if (current() != null || !opened) return false
        val none = try {
            shelf.read() == null
        } catch (_: Exception) {
            false
        }
        return none && start(newBooks(currency))
    }

    /** Everything in the books, as the backup file's text; null when the phone has none. */
    fun backup(): String? = current()?.shown?.value?.backup(Instant.ofEpochMilli(clock()))?.text()

    /** Opens a backup file's books on this phone, in place of its own while those are still empty. False when they are
     * not, or the server has the books.
     *
     * @throws Refused when the file is not a backup, or is damaged. */
    @Synchronized
    fun restore(text: String): Boolean {
        val now = current()
        if (!opened || (now != null && (now.mark.epoch != OWN || now.shown.value.begun()))) return false
        return start(Backup.read(text).rows(Instant.ofEpochMilli(clock())))
    }

    /** What a backup file holds, for the person to see before they open it.
     *
     * @throws Refused when the file is not a backup, or is damaged. */
    fun inBackup(text: String): RestoreSummary {
        val file = Backup.read(text)
        val rows = file.rows(Instant.ofEpochMilli(clock()))
        return RestoreSummary(
            accounts = rows.size()?.accounts ?: 0,
            categories = file.categories.size,
            contacts = file.contacts.size,
            transactions = rows.entries.size,
            tags = rows.tags.size,
            dateFrom = rows.entries.minOfOrNull { it.date },
        )
    }

    private fun start(rows: Rows): Boolean {
        val day = phoneDay().toString()
        return keepOwn(rows, State(Mark(OWN, 0, day, day), Tables(), lazy { Rows() }, lazy { Ledger(Rows()) }))
    }

    /** Whose books these are, as the server knows them; null for the phone's own. */
    val owner: String? get() = if (own) null else shelf.owner

    /** How much the person has put in the books; null for nothing yet, or no books. */
    val size: BooksSize? get() = current()?.shown?.value?.size()

    /** Whether [other] holds the same books, whatever each calls its rows: one was made from the other's backup. */
    fun sameAs(other: Copy): Boolean = current()?.shown?.value?.likeness() == other.current()?.shown?.value?.likeness()

    /** Puts the server's books of [who], as they were just downloaded, in place of the phone's. */
    @Synchronized
    fun take(books: Stored, who: String?) {
        leave()
        shelf.write(Change(books.mark, startOver = true, books.rows, emptyList()), emptyList())
        shelf.owner = who
        opened = true
        state = state(books.mark, Tables.of(books.rows), emptyList())
        touch()
    }

    /** Keeps the books on this phone alone from now on, as they are shown: the server's stay as they are. */
    @Synchronized
    fun part(): Boolean {
        val from = current() ?: return false
        if (from.mark.epoch == OWN) return true
        val rows = from.shown.value
        leave()
        start(rows)
        shelf.owner = null
        return true
    }

    /** What a sync under way still brings, and what was sent before, no longer counts. */
    private fun leave() {
        visit++
        arrived = emptyList()
        arrivedFrom = null
        made.clear()
        queue.value = emptyList()
        distrusted = false
    }

    /** Keeps the phone's own books as they are now: only the rows that changed are written. */
    private fun keepOwn(rows: Rows, from: State): Boolean {
        val (changed, gone) = from.tables.changesTo(rows)
        val change = Change(from.mark.copy(revision = from.mark.revision + 1), startOver = from.mark.revision == 0L, changed, gone)
        shelf.write(change, emptyList())
        state = state(change.mark, from.tables.with(change), emptyList())
        return true
    }

    /** The server's day; once the phone's day has moved on since the last sync, whichever is later. */
    private fun today(mark: Mark): LocalDate {
        if (mark.epoch == OWN) return phoneDay()
        val told = LocalDate.parse(mark.today)
        val now = phoneDay()
        return if (now.toString() == mark.phoneDay) told else maxOf(told, now)
    }

    /** What the pages show of an entry now, for [make] to know what a form opened on: the revision, and what was done here
     * since to it and to what it may be on (an envelope merged, a tag renamed). Taken before the entry is read, so it can
     * only be too old, never too new. */
    @Synchronized
    fun seen(entryId: String): String? {
        val mark = current()?.mark ?: return null
        val live = queue.value.live()
        val here = live.filter { it.action.id == entryId }.joinToString(",") { it.key }
        val around = live.filter { it.action is OnBooks }.joinToString(",") { it.key }
        return "${mark.epoch} ${mark.revision} $here $around"
    }

    /** The pages and what they show of one entry, both of the same moment. */
    @Synchronized
    fun look(entryId: String): Pair<Pages, String>? = pages()?.let { it to seen(entryId)!! }

    /** The revision that what the person saw stands for. What came in from elsewhere while they typed does not count: they
     * have not seen it. Their own changes do. */
    private fun basis(seen: String): Long {
        val (epoch, revision, here, around) = seen.split(' ')
        if (epoch != state?.mark?.epoch) return 0
        val basis = here.split(',').mapNotNull { made[it]?.revision }.plus(revision.toLong()).max()
        return around.split(',').mapNotNull { made[it] }.fold(basis) { at, one ->
            val upTo = one.revision ?: 0
            if (one.before != null && at in one.before..<upTo) upTo else at
        }
    }

    /** Does something to the books here and now, all of it or nothing, and keeps it to be sent. [seen] is what the person
     * was looking at when they began. What was stuck on the same entry goes: they did this looking at what the server
     * has. False while the phone has no books.
     *
     * @throws Refused when the rules say no. */
    @Synchronized
    fun make(actions: List<Action>, seen: String? = null): Boolean {
        val from = current() ?: return false
        val today = today(from.mark).toString()
        val added = actions.mapIndexed { i, action ->
            Waiting(
                key = newId(),
                action = if (action is OnEntry) action.basedOn(basis(seen ?: seen(action.id)!!)) else action,
                made = Instant.ofEpochMilli(clock()).plusMillis(i.toLong()).toString(),
                today = today,
            )
        }
        val rows = added.fold(from.shown.value) { rows, one -> rows.with(one.action, Instant.parse(one.made), today) }
        if (from.mark.epoch == OWN) return keepOwn(rows, from)
        wait(actions.fold(queue.value) { left, action -> left.without(action.id) } + added)
        return true
    }

    /** The person's choice on a change that is stuck: send it again, over what the server has. */
    @Synchronized
    fun again(key: String) {
        val from = current() ?: return
        wait(queue.value.again(key, from.mark.revision))
    }

    /** Their other choice: what they did is dropped, and what the server has stays. */
    @Synchronized
    fun giveUp(key: String) {
        val stuck = queue.value.firstOrNull { it.key == key && it.stuck != null } ?: return
        wait(queue.value.without(stuck.action.id))
    }

    /** Keeps what waits now and shows the books with it. */
    @Synchronized
    private fun wait(waiting: List<Waiting>) {
        if (waiting == queue.value) return
        shelf.write(null, waiting)
        state = state?.let { state(it.mark, it.tables, waiting) }
        queue.value = waiting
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

    /** Sends what waits, then reads what changed. */
    suspend fun sync(force: Boolean = true) = syncing.withLock {
        val whose = visit
        val asked = touched.get()
        val fresh = current() != null && seen >= asked && clock() - syncedAt < FRESH_MS && queue.value.unsent().isEmpty()
        if (distrusted || !opened || own || (!force && fresh)) return@withLock
        send(whose)
        val from = current()
        // A copy that does not come to the server's totals is thrown away and the books downloaded again.
        if (!bring(from, whose) && !(from != null && bring(null, whose))) {
            distrusted = true
            drop(whose)
        }
        seen = asked
        syncedAt = clock()
    }

    /** Sends what waits, oldest first, each until it is answered: one whose answer was lost is sent again as it was. */
    private suspend fun send(whose: Int) {
        while (true) {
            val epoch = current()?.mark?.epoch ?: return
            val next = queue.value.unsent().firstOrNull() ?: return
            val answer = try {
                feed.send(SyncSend(epoch, next.key, next.action))
            } catch (e: ApiError) {
                // Only a form the server cannot read is the change's own fault; the rest waits for a better moment.
                if (e.status !in UNREADABLE) throw e
                SyncSent("refused", reason = e.message)
            }
            if (answer.status == "reset") return // the books started anew: reading them says so too
            if (!settle(whose, next.key, answer)) return
        }
    }

    @Synchronized
    private fun settle(whose: Int, key: String, answer: SyncSent): Boolean {
        val mark = state?.mark
        if (whose != visit || mark == null) return false
        val before = queue.value
        if (answer.status == "done") made[key] = answer
        wait(before.answered(key, answer).after(mark, startedAnew = false) { emptySet() })
        return queue.value != before
    }

    /** Reads what changed since `from` (everything, for none) and keeps it. False when the result is not what the
     * server says it must be; nothing is kept then. */
    private suspend fun bring(from: State?, whose: Int): Boolean {
        val began = from?.mark?.let { it.epoch to it.revision }
        if (arrivedFrom != began) arrived = emptyList()
        arrivedFrom = began
        while (arrived.lastOrNull()?.more != false) {
            val last = arrived.lastOrNull()
            val page = feed.read(last?.epoch ?: began?.first, last?.revision ?: began?.second ?: 0)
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
        keep(whose, change, from, tables)
        return true
    }

    /** Writes a change of the copy and shows it, with what still waits; nothing once the person has signed out. */
    @Synchronized
    private fun keep(whose: Int, change: Change, from: State?, tables: Tables) {
        if (whose != visit) return
        val mark = change.mark
        val before = queue.value
        val startedAnew = from != null && from.mark.epoch != mark.epoch
        val waiting = before.after(mark, startedAnew) { tables.rows().entries.mapTo(mutableSetOf()) { it.id } }
        shelf.write(change, waiting)
        state = if (tables === from?.tables && waiting == before) state?.moved(mark) else state(mark, tables, waiting)
        queue.value = waiting
    }

    /** The copy cannot be trusted: the server's pages are used. */
    @Synchronized
    private fun drop(whose: Int) {
        if (whose != visit) return
        shelf.drop()
        state = null
    }

    /** Signing out: nothing of the person's stays. */
    @Synchronized
    fun forget() {
        visit++
        opened = true
        state = null
        queue.value = emptyList()
        distrusted = false
        touch()
        shelf.clear()
    }

    /** Says whose the books are, where a sign-in from before they were kept did not. */
    @Synchronized
    fun belongTo(who: String?) {
        if (shelf.owner == null) shelf.owner = who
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
        private val SERVER_CANNOT = setOf(404, 405, 408, 429, 500, 502, 503, 504)

        /** What the server answers to a change it cannot make sense of (a date out of range, a tag it does not take). */
        private val UNREADABLE = setOf(400, 413, 422)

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

/** A shelf that only passes the server's books on: they are read whole before anything on the phone is changed. */
internal class Passing : Shelf {
    var stored: Stored? = null
        private set
    override var owner: String? = null
    override fun read(): Stored? = null
    override fun waiting(): List<Waiting> = emptyList()
    override fun write(change: Change?, waiting: List<Waiting>) {
        if (change != null) stored = Stored(change.mark, change.rows)
    }
    override fun drop() {
        stored = null
    }
    override fun clear() = drop()
}

/** The pages the phone works out itself. */
class Pages(private val kept: Ledger, val today: LocalDate) {
    val accounts = AccountPages(kept, today)
    val lists = ListPages(kept, today)
    val envelopes = EnvelopePages(kept, today)
    val sorting = SortingPages(kept, today, envelopes)
    val contacts = ContactsPages(kept)
    val entries = EntryPages(kept, today, sorting)
    val forms = FormPages(kept, today, lists, contacts, entries)
    val books = BookForms(kept, today)
    val dealings = ContactsForms(kept, today, contacts, forms)

    internal val export get() = Export(kept, today)

    /** The person's own settings, as the server tells them. */
    val profile = with(kept.profile) { ProfileRead(currency, firstName, lastName, kept.typeOrder) }

    /** What the entries that put a balance right are posted against: a new name for it when the books have none yet. */
    val openingBalances: String = kept.openingBalances ?: newId()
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

    /** What makes these books into [rows]: the rows that are new or changed, and the ones that are gone. */
    fun changesTo(rows: Rows): Pair<List<StoredRow>, List<Pair<String, String>>> {
        val changed = mutableListOf<StoredRow>()
        val gone = mutableListOf<Pair<String, String>>()
        for ((table, now) in rows.byTable()) {
            val before = tables[table].orEmpty()
            val had = before.values.toHashSet()
            val new = now.filter { it !in had }.map { stored(table, it) }
            val stay = now.toHashSet()
            val keys = new.mapTo(HashSet()) { it.key }
            changed += new
            before.forEach { (key, row) -> if (row !in stay && key !in keys) gone += table to key }
        }
        return changed to gone
    }

    private fun stored(table: String, row: Any): StoredRow {
        @Suppress("UNCHECKED_CAST")
        val written = json.encodeToJsonElement(READ.getValue(table) as KSerializer<Any>, row).jsonObject
        return StoredRow(table, Copy.keyOf(table, written), written.toString())
    }

    private fun Rows.byTable(): Map<String, List<Any>> = mapOf(
        "profiles" to listOf(profile),
        "accounts" to accounts,
        "transactions" to entries,
        "postings" to lines,
        "tags" to tags,
        "transaction_tags" to entryTags,
        "envelopes" to envelopes,
        "moves" to moves,
        "legs" to legs,
        "contacts" to contacts,
        "dealings" to dealings,
        "obligations" to obligations,
        "settlements" to settlements,
        "splits" to splits,
        "shares" to shares,
    )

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
