package app.finode.data.books

import android.app.Application
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** The copy on the phone's own SQLite: what one launch writes, the next reads. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class)
class SqliteShelfTest {
    @get:Rule
    val folder = TemporaryFolder()

    private val file by lazy { folder.root.resolve("books/books.db") }

    private fun mark(revision: Long) = Mark("one", revision, "2026-09-10", "2026-09-11")

    private fun row(id: String, body: String = "{\"name\":\"It's $id\"}") = StoredRow("accounts", id, body)

    @Test
    fun `an empty phone has no copy`() = assertNull(SqliteShelf(file).read())

    @Test
    fun `changes add up across launches`() {
        SqliteShelf(file).write(Change(mark(1), true, listOf(row("a"), row("b")), emptyList()), emptyList())
        SqliteShelf(file).write(Change(mark(2), false, listOf(row("a", "{}"), row("c")), listOf("accounts" to "b", "tags" to "none")), emptyList())
        val stored = SqliteShelf(file).read()!!
        assertEquals(mark(2), stored.mark)
        assertEquals(setOf(row("a", "{}"), row("c")), stored.rows.toSet())
    }

    @Test
    fun `starting over leaves nothing of the old books`() {
        val shelf = SqliteShelf(file)
        shelf.write(Change(mark(1), true, listOf(row("a")), emptyList()), emptyList())
        shelf.write(Change(Mark("two", 1, "2026-09-10", "2026-09-10"), true, listOf(row("z")), emptyList()), emptyList())
        assertEquals(listOf(row("z")), shelf.read()!!.rows)
    }

    @Test
    fun `a cleared shelf can be written again`() {
        val shelf = SqliteShelf(file)
        shelf.write(Change(mark(1), true, listOf(row("a")), emptyList()), emptyList())
        shelf.clear()
        assertNull(shelf.read())
        shelf.write(Change(mark(1), true, listOf(row("b")), emptyList()), emptyList())
        assertEquals(listOf(row("b")), SqliteShelf(file).read()!!.rows)
    }

    @Test
    fun `what waits is written with the copy and outlives it`() {
        val shelf = SqliteShelf(file)
        val waiting = listOf(
            Waiting("key-one", DeleteEntry("a", 7), "2026-09-10T06:00:00Z", "2026-09-10", stuck = Stuck("it is closed")),
            Waiting("key-two", MoveMoney("b", MoveForm("2026-09-10", to = "home", amount = "10")), "2026-09-10T06:00:00Z", "2026-09-10", saved = 9),
        )
        shelf.owner = "ada"
        shelf.write(Change(mark(1), true, listOf(row("a")), emptyList()), waiting)
        assertEquals(waiting, SqliteShelf(file).waiting())
        shelf.drop()
        assertNull(SqliteShelf(file).read())
        assertEquals(waiting, SqliteShelf(file).waiting())
        shelf.write(null, waiting.drop(1))
        assertEquals(waiting.drop(1), SqliteShelf(file).waiting())
        assertEquals("ada", SqliteShelf(file).owner)
        shelf.clear()
        assertEquals(emptyList<Waiting>(), SqliteShelf(file).waiting())
        assertNull(SqliteShelf(file).owner)
    }
}
