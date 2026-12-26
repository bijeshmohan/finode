package app.finode.data.api

import java.nio.file.Files
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class OutboxTest {
    private val form = EntryForm(kind = "expense", date = "2026-12-10", payee = "Chai", rows = listOf(EntryRow("bank", "credit", "20"), EntryRow("food", "debit", "20")))

    private fun place() = Files.createTempDirectory("outbox").resolve("outbox.json").toFile()

    @Test
    fun entriesWaitInOrderAndSurviveARestart() {
        val file = place()
        val box = Outbox(file)
        box.claim("me@example.com")
        box.add(form, "Chai", "20", "expense")
        box.add(form.copy(payee = "Bus"), "Bus", "15", "expense")
        val again = Outbox(file)
        assertEquals(listOf("Chai", "Bus"), again.items.value.map { it.title })
        assertEquals(box.items.value.map { it.id }, again.items.value.map { it.id })
        assertEquals(form, again.items.value.first().form)
    }

    @Test
    fun eachEntryHasItsOwnKey() {
        val box = Outbox(place())
        box.add(form, "Chai", "20", "expense")
        box.add(form, "Chai", "20", "expense")
        assertEquals(2, box.items.value.map { it.id }.toSet().size)
    }

    @Test
    fun removingAndTryingAgain() {
        val box = Outbox(place())
        box.add(form, "Chai", "20", "expense")
        box.add(form, "Bus", "15", "expense")
        val first = box.items.value.first()
        box.remove(first.id)
        assertEquals(listOf("Bus"), box.items.value.map { it.title })
        assertNull(box.items.value.first().problem)
    }

    @Test
    fun anotherPersonSigningInDropsWhatWasLeft() {
        val file = place()
        val box = Outbox(file)
        box.claim("me@example.com")
        box.add(form, "Chai", "20", "expense")
        box.claim("me@example.com")
        assertEquals(1, box.items.value.size)
        box.claim("someone@example.com")
        assertEquals(0, box.items.value.size)
    }

    @Test
    fun entriesSavedBeforeAnyoneClaimedThemStay() {
        val box = Outbox(place())
        box.add(form, "Chai", "20", "expense")
        box.claim("me@example.com")
        assertEquals(1, box.items.value.size)
    }

    @Test
    fun signingOutLeavesNothing() {
        val file = place()
        val box = Outbox(file)
        box.claim("me@example.com")
        box.add(form, "Chai", "20", "expense")
        box.clear()
        assertEquals(0, Outbox(file).items.value.size)
    }
}

class ViewCacheTest {
    @Test
    fun keepsTheLastAnswerPerAddressAndForgetsOnClear() {
        val cache = ViewCache(Files.createTempDirectory("views").toFile())
        cache.write("https://x/api/views/home", "{\"a\":1}")
        cache.write("https://x/api/views/home", "{\"a\":2}")
        cache.write("https://x/api/views/home?month=2026-11", "{\"a\":3}")
        assertEquals("{\"a\":2}", cache.read("https://x/api/views/home"))
        assertEquals("{\"a\":3}", cache.read("https://x/api/views/home?month=2026-11"))
        cache.clear()
        assertNull(cache.read("https://x/api/views/home"))
    }

    @Test
    fun clearsAwayOnlyWhatIsOld() {
        val dir = Files.createTempDirectory("views").toFile()
        val cache = ViewCache(dir)
        cache.write("old", "1")
        dir.listFiles()!!.single().setLastModified(1_000_000)
        cache.write("new", "2")
        cache.forgetBefore(2_000_000)
        assertNull(cache.read("old"))
        assertEquals("2", cache.read("new"))
    }
}
