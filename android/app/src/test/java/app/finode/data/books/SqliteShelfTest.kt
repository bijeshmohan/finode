package app.finode.data.books

import android.app.Application
import kotlinx.serialization.json.Json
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

    /** Until 2026-12-27 a contact was called a person: what such an app wrote down is still read, and sent, after it is updated. */
    @Test
    fun `what waited when a contact was called a person is not lost`() {
        val json = Json { ignoreUnknownKeys = true }
        fun read(action: String): Action {
            val body = """{"key":"key-one","made":"2026-12-27T06:00:00Z","today":"2026-12-27","action":$action}"""
            return json.decodeFromJsonElement(Waiting.serializer(), asCalledNow(json.parseToJsonElement(body))).action
        }
        assertEquals(AddContact("a", NewContact("Asha")), read("""{"do":"add_person","id":"a","person":{"name":"Asha"}}"""))
        assertEquals(ChangeContact("a", ContactChange(phone = "98")), read("""{"do":"change_person","id":"a","change":{"phone":"98"}}"""))
        assertEquals(
            listOf(ArchiveContact("a"), RestoreContact("a"), RemoveContact("a")),
            listOf("archive", "restore", "remove").map { read("""{"do":"${it}_person","id":"a"}""") },
        )
        val settled = read("""{"do":"settle","id":"s","person_id":"a","settlement":{"direction":"sent","amount":"5","date":"2026-12-27","account_id":"b"}}""")
        assertEquals("a", (settled as Settle).contactId)
        val bill = read(
            """{"do":"record","id":"r","form":{"kind":"expense","date":"2026-12-27","rows":[],""" +
                """"share":{"kind":"expense","method":"equal","people":[{"contact_id":"a"}]}}}""",
        )
        assertEquals(listOf("a"), (bill as Record).form.share!!.contacts.map { it.contactId })
        assertEquals(DeleteTag("goa"), read("""{"do":"delete_tag","tag":"goa"}"""))
    }
}
