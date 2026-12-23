package app.finode.api

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit

/** Brings the books on the phone up to date in the background, and keeps a copy of what the server still answers (the
 * Add screen's choices, Home, the profile), so everything opens at once (2026-12-13: the apps should feel instant).
 * While the phone has no books (a server without the change feed), every page is read and kept as a copy instead.
 * Failures are left alone: it is only a head start. */
object Prefetch {
    /** Every page is read again at most this often; the main pages whenever the books change. */
    private const val EVERY_MS = 15 * 60 * 1000L
    @Volatile private var lastEverything = 0L
    private val running = Mutex()

    /** Signing out: the next person's pages are all read at once. */
    fun forget() {
        lastEverything = 0L
    }

    /** [everything]: the main pages and every account, category, person and recent entry behind them; else the main
     * pages only (after a change). The pages behind are read at most every 15 minutes, one run at a time. */
    suspend fun run(api: Api, everything: Boolean): Unit = coroutineScope {
        val books = async { quietly { api.refreshBooks() } }
        // The main pages, the Add screen's choices first: what a person opens first. Side by side.
        val form = async { quietly { api.entryForm() } }
        val home = async { quietly { api.home() } }
        val profile = async { quietly { api.profile() } }
        listOf(books, form, home, profile).forEach { it.await() }
        if (api.hasBooks) return@coroutineScope

        val list = async { quietly { api.transactions() } }
        val budget = async { quietly { api.envelopes() } }
        val accounts = async { quietly { api.accounts() } }
        val spending = async { quietly { api.categories("expense") } }
        val earning = async { quietly { api.categories("income") } }
        val people = async { quietly { api.people() } }
        val envelopeIds = budget.await()?.let { it.short + it.rows }.orEmpty().map { it.envelopeId }
        val recent = list.await()
        val accountIds = accounts.await()?.kinds.orEmpty().flatMap { kind -> kind.cards.map { it.id } }
        val categoryIds = (spending.await()?.rows.orEmpty() + earning.await()?.rows.orEmpty()).map { it.id }
        val personIds = people.await()?.rows.orEmpty().map { it.id }

        if (!everything) return@coroutineScope
        if (System.currentTimeMillis() - lastEverything < EVERY_MS) return@coroutineScope
        if (!running.tryLock()) return@coroutineScope
        try {
            lastEverything = System.currentTimeMillis()
            val reads = mutableListOf<suspend () -> Unit>()
            accountIds.forEach { id -> reads += { quietly { api.account(id) } } }
            categoryIds.forEach { id -> reads += { quietly { api.category(id) } } }
            personIds.forEach { id -> reads += { quietly { api.person(id) } } }
            envelopeIds.forEach { id -> reads += { quietly { api.envelope(id) } } }
            reads += { quietly { api.todo() } }
            reads += { quietly { api.comingUp() } }
            reads += { quietly { api.tags() } }
            // An entry hardly changes once saved: only those the phone has no copy of yet (opening one reads it again).
            recent?.rows.orEmpty().map { it.id }.forEach { id ->
                if (savedCopy { api.entry(id) } == null) reads += { quietly { api.entry(id) } }
            }
            // A few at a time, so the server is never flooded.
            val gate = Semaphore(4)
            coroutineScope { reads.forEach { read -> launch { gate.withPermit { read() } } } }
        } finally {
            running.unlock()
        }
    }
}

/** A read whose failure is left alone (but not its cancellation). */
private suspend fun <T> quietly(read: suspend () -> T): T? =
    try {
        read()
    } catch (e: CancellationException) {
        throw e
    } catch (_: Exception) {
        null
    }
