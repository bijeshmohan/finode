package app.finode.books

import app.finode.api.ApiError
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.yield
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.time.LocalDate

/** A shelf that is only memory: written whole or not at all, like the file. */
class MemoryShelf : Shelf {
    var stored: Stored? = null
    override fun read() = stored
    override fun clear() {
        stored = null
    }
    override fun write(change: Change) {
        val rows = (if (change.startOver) emptyList() else stored!!.rows).associateBy { it.table to it.key }
        stored = Stored(change.mark, ((rows + change.rows.associateBy { it.table to it.key }) - change.deleted.toSet()).values.toList())
    }
}

/** The server's side of the feed over a worked example's rows, as docs/developer/reference/sync.md describes it. */
private class Server(example: JsonObject) {
    var epoch = "one"
    var today = "2026-09-10"
    var page = 40
    var asked = 0
    var failAt = -1
    private var latest = 0L
    private val rows = linkedMapOf<Pair<String, String>, Pair<Long, JsonObject?>>()

    init {
        for ((table, all) in example.getValue("rows").jsonObject) all.jsonArray.forEach { put(table, it.jsonObject) }
    }

    fun put(table: String, row: JsonObject) {
        rows[table to Copy.keyOf(table, row)] = ++latest to row
    }

    fun delete(table: String, row: JsonObject) {
        rows[table to Copy.keyOf(table, row)] = ++latest to null
    }

    fun all(table: String): List<JsonObject> = rows.filterKeys { it.first == table }.values.mapNotNull { it.second }

    fun restart(name: String) {
        epoch = name
    }

    var totals: () -> SyncTotals = {
        fun sum(table: String, of: String, amount: (JsonObject) -> String) =
            all(table).groupBy { text(it, of) }.mapValues { (_, on) -> on.fold(ZERO) { s, r -> s + amount(r).toBigDecimal() }.toPlainString() }
        SyncTotals(
            sum("postings", "account_id") { (if (text(it, "side") == "debit") "" else "-") + text(it, "amount") },
            sum("legs", "envelope_id") { text(it, "amount") },
        )
    }

    fun answer(epoch: String?, after: Long): SyncPage {
        if (asked++ == failAt) throw ApiError("no network", offline = true)
        val reset = epoch != null && epoch != this.epoch
        val from = if (epoch == null || reset) 0 else after
        val due = rows.entries.filter { it.value.first > from }.sortedBy { it.value.first }
        val some = due.take(page)
        val more = due.size > some.size
        return SyncPage(
            epoch = this.epoch,
            revision = some.lastOrNull()?.value?.first ?: from,
            reset = reset,
            more = more,
            today = today,
            rows = some.filter { it.value.second != null }.groupBy({ it.key.first }, { it.value.second!! }),
            deleted = some.filter { it.value.second == null }.groupBy({ it.key.first }, { it.key.second }),
            totals = if (more) null else totals(),
        )
    }

    companion object {
        fun text(row: JsonObject, name: String) = (row.getValue(name) as JsonPrimitive).content
    }
}

class CopyTest {
    private val example = Json.parseToJsonElement(File(System.getProperty("finode.worked")!!, "household.json").readText()).jsonObject
    private val server = Server(example)
    private val shelf = MemoryShelf()
    private var day = LocalDate.parse("2026-09-10")
    private var now = 0L
    private fun copy() = Copy(shelf, { day }, { now }) { epoch, after -> server.answer(epoch, after) }

    /** What a phone that downloads everything now would show. */
    private fun assertAsFresh(copy: Copy) = runBlocking {
        val fresh = Copy(MemoryShelf(), { day }, { now }) { epoch, after -> server.answer(epoch, after) }
        fresh.sync()
        for (pages in listOf(copy.pages()!!, copy().pages()!!)) { // in memory, and read again from the shelf
            assertEquals(fresh.pages()!!.accounts.accounts(), pages.accounts.accounts())
            assertEquals(fresh.pages()!!.lists.transactions(), pages.lists.transactions())
        }
    }

    private fun changed(row: JsonObject, vararg to: Pair<String, String>) = JsonObject(row + to.associate { it.first to JsonPrimitive(it.second) })

    @Test
    fun `the first download comes in pages and is kept`() = runBlocking {
        val copy = copy()
        assertNull(copy.pages())
        copy.sync()
        assertTrue(server.asked > 2)
        assertAsFresh(copy)
    }

    @Test
    fun `a change and a delete arrive on their own`() = runBlocking {
        val copy = copy()
        copy.sync()
        val before = server.asked
        val entry = server.all("transactions").first { Server.text(it, "payee") == "DMart" }
        server.put("transactions", changed(entry, "payee" to "Renamed"))
        val gone = server.all("transactions").first { Server.text(it, "payee") == "Milk" }
        val id = Server.text(gone, "id")
        val moves = server.all("moves").filter { Server.text(it, "transaction_id") == id }
        val moveIds = moves.map { Server.text(it, "id") }
        server.delete("transactions", gone)
        server.all("postings").filter { Server.text(it, "transaction_id") == id }.forEach { server.delete("postings", it) }
        server.all("legs").filter { Server.text(it, "move_id") in moveIds }.forEach { server.delete("legs", it) }
        moves.forEach { server.delete("moves", it) }
        copy.sync()
        assertEquals(before + 1, server.asked)
        val payees = copy.pages()!!.lists.filters().merchants
        assertTrue("Renamed" in payees && "Milk" !in payees)
        assertAsFresh(copy)
    }

    @Test
    fun `a download cut off shows nothing and carries on from where it stopped`() = runBlocking {
        val copy = copy()
        server.failAt = 2
        val failed = runCatching { copy.sync() }.exceptionOrNull()
        assertTrue((failed as ApiError).offline)
        assertNull(copy.pages())
        assertNull(shelf.stored)
        val whole = Server(example).let { other ->
            Copy(MemoryShelf(), { day }, { now }) { e, a -> other.answer(e, a) }.sync()
            other.asked
        }
        copy.sync()
        assertEquals("two pages had arrived, one call failed", whole + 1, server.asked)
        assertAsFresh(copy)
    }

    @Test
    fun `books that start again replace the copy`() = runBlocking {
        val copy = copy()
        copy.sync()
        server.all("tags").forEach { server.delete("tags", it) }
        server.restart("two")
        copy.sync()
        assertEquals("two", shelf.stored!!.mark.epoch)
        assertTrue(shelf.stored!!.rows.none { it.table == "tags" })
        assertAsFresh(copy)
    }

    @Test
    fun `a copy that went wrong is downloaded again`() = runBlocking {
        copy().sync()
        // A line goes missing on the phone.
        shelf.stored = shelf.stored!!.let { s -> Stored(s.mark, s.rows - s.rows.first { it.table == "postings" }) }
        val copy = copy()
        server.put("tags", server.all("tags").first())
        copy.sync()
        assertAsFresh(copy)
    }

    @Test
    fun `books the server itself does not vouch for are not shown`() = runBlocking {
        server.totals = { SyncTotals(mapOf("nobody" to "1.00")) }
        val copy = copy()
        copy.sync()
        assertNull(copy.pages())
        val asked = server.asked
        copy.freshen()
        assertEquals(asked, server.asked)
    }

    @Test
    fun `a page asks again only after a while or a change from this phone`() = runBlocking {
        val copy = copy()
        copy.freshen()
        val asked = server.asked
        copy.freshen()
        assertEquals(asked, server.asked)
        copy.touch()
        copy.freshen()
        assertEquals(asked + 1, server.asked)
        now += 31_000
        copy.freshen()
        assertEquals(asked + 2, server.asked)
    }

    @Test
    fun `with no network the copy still answers, and the day moves on`() = runBlocking {
        val copy = copy()
        copy.sync()
        server.failAt = server.asked
        day = day.plusDays(3)
        now += 60_000
        copy.freshen()
        assertEquals(LocalDate.parse("2026-09-13"), copy.pages()!!.today)
    }

    @Test
    fun `a page opens while a sync waits, and a sign-out leaves nothing behind`() = runBlocking {
        copy().sync()
        val gate = CompletableDeferred<Unit>()
        val copy = Copy(shelf, { day }, { now }) { epoch, after ->
            gate.await()
            server.answer(epoch, after)
        }
        server.put("tags", server.all("tags").first())
        val sync = async { copy.sync() }
        yield()
        assertNotNull(copy.pages())
        copy.forget()
        gate.complete(Unit)
        sync.await()
        assertNull(copy.pages())
        assertNull(shelf.stored)
    }
}
